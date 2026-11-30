"""Agent navigateur : Claude décide, l'extension (les « mains ») exécute.

Protocole :
  1. GET  /api/agent/next      → l'extension reçoit une candidature à traiter (URL à ouvrir) ;
  2. POST /api/agent/step      → elle envoie l'instantané de la page, reçoit les actions à exécuter ;
     … répété jusqu'à « stop » (envoyée, intervention requise, abandon) ;
  3. POST /api/agent/proof     → capture d'écran de la page de confirmation.

Garde-fous appliqués ICI, quoi que réponde Claude :
  - CAPTCHA ou champ mot de passe détectés par l'extension → arrêt et notification, sans appel à Claude ;
  - aucun remplissage de champ mot de passe ;
  - envoi final seulement si le site est au niveau « auto » dans le registre ; sinon « prefilled »
    (l'utilisateur clique lui-même) ;
  - nombre d'étapes plafonné, limite quotidienne d'envois, interrupteur général « pause » ;
  - « Envoyée » seulement avec une page de confirmation ; sinon « incertaine ».
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import AppStatus, Application, Event, Offer, SiteLevel, SubmitMode, User, now
from . import ats_rules, pipeline, queue, sites, usage
from .brain import brain_for

FINAL_SUBMIT = re.compile(r"(envoyer|soumettre|valider)\s+(ma\s+|la\s+)?candidature|^\s*(submit|send)(\s+application)?\s*$|"
                          r"^\s*(envoyer|soumettre)\s*$", re.I)
PASSWORD_TYPES = {"password"}
MAX_VISION = 6                      # captures d'écran envoyées à Claude au plus par candidature
MAX_ATTEMPT = timedelta(minutes=20)  # durée maximale d'une tentative avant abandon motivé
VISION_STATES = {"login_required", "captcha", "expired", "confirmation"}   # états où une capture n'apporte rien


def sent_today(db: Session, user_id: int) -> int:
    since = now() - timedelta(days=1)
    return db.scalar(select(func.count(Event.id)).where(Event.user_id == user_id, Event.kind == "submit_click",
                                                         Event.created_at >= since)) or 0


READ_LEASE = timedelta(minutes=10)


def read_job(db: Session, user: User) -> dict | None:
    """Prochaine fiche d'offre à lire dans le navigateur (sites qui refusent les serveurs). Réservée 10 min."""
    lease = now() - READ_LEASE
    for o in db.scalars(select(Offer).where(Offer.user_id == user.id, Offer.score.is_(None),
                                            Offer.source.in_(pipeline.BROWSER_READ_SOURCES), Offer.description == "")
                        .order_by(Offer.id).limit(50)):
        since = (o.score_reasons or {}).get("reading_since")
        if since and since > lease.isoformat():
            continue
        o.score_reasons = {**(o.score_reasons or {}), "reading_since": now().isoformat()}
        return {"kind": "read", "offer_id": o.id, "url": o.url}
    return None


def receive_read(db: Session, user: User, offer: Offer, ld_blocks: list[str]) -> dict:
    """Fiche lue par l'extension : on complète l'offre, puis l'analyse est lancée."""
    from .discovery import careers, wttj
    ld = careers.job_ld("".join(f'<script type="application/ld+json">{b}</script>' for b in ld_blocks[:10]))
    reasons = {k: v for k, v in (offer.score_reasons or {}).items() if k != "reading_since"}
    if not ld:
        offer.score, offer.score_reasons = 0, {**reasons, "reasons": [], "gaps": ["Offre introuvable ou retirée"],
                                               "dealbreaker": "Offre introuvable ou retirée"}
        return {"ok": True, "status": "unavailable"}
    f = wttj.from_page(ld)
    if f["valid_through"] and f["valid_through"][:10] < now().date().isoformat():
        offer.score, offer.score_reasons = 0, {**reasons, "reasons": [], "gaps": ["Offre expirée"], "dealbreaker": "Offre expirée"}
        return {"ok": True, "status": "expired"}
    for k in ("title", "company", "location", "contract", "description", "published_at"):
        if f[k]:
            setattr(offer, k, f[k])
    offer.remote = offer.remote or f["remote"]
    if not offer.description:
        offer.description = "(fiche sans description)"
    offer.score_reasons = reasons
    queue.enqueue(db, "match", {"offer_id": offer.id}, user.id, dedupe_key=f"match:{offer.id}")
    return {"ok": True, "status": "read"}


MAX_INTERRUPTIONS = 3
STALE_APPLYING = timedelta(minutes=5)


def interrupt(db: Session, user: User, app: Application, reason: str) -> None:
    """Tentative interrompue (onglet fermé, extension arrêtée, page illisible) : nouvel essai, 3 au plus, puis échec motivé.
    Jamais de nouvel essai si un envoi a pu partir : la candidature passe alors « à vérifier » pour éviter un doublon."""
    if app.status != AppStatus.applying:
        return
    if db.scalar(select(Event.id).where(Event.application_id == app.id, Event.kind == "submit_click",
                                       Event.created_at >= datetime.fromisoformat(app.proof.get("attempt_started") or now().isoformat())).limit(1)):
        pipeline.transition(db, app, AppStatus.uncertain, "Interrompue après le clic d'envoi : à vérifier, pas de nouvel essai")
        return
    n = int(app.proof.get("interruptions", 0)) + 1
    app.proof = {**app.proof, "interruptions": n}
    if n >= MAX_INTERRUPTIONS:
        app.error = f"L'extension n'a pas pu terminer cette candidature ({reason})."
        pipeline.transition(db, app, AppStatus.failed, app.error)
    else:
        app.agent_steps = 0
        pipeline.transition(db, app, AppStatus.queued, f"Interrompue ({reason}) : nouvel essai {n + 1} sur {MAX_INTERRUPTIONS}")


def paused_stop(db: Session, user: User, app: Application) -> dict | None:
    """Pilote mis en pause pendant un dépôt : on s'arrête avant l'envoi. Si l'envoi est peut-être parti, on termine."""
    if not user.paused or app.status != AppStatus.applying:
        return None
    if db.scalar(select(Event.id).where(Event.application_id == app.id, Event.kind == "submit_click",
                                       Event.created_at >= datetime.fromisoformat(app.proof.get("attempt_started") or now().isoformat())).limit(1)):
        return None
    app.agent_session, app.agent_steps = None, 0
    pipeline.transition(db, app, AppStatus.queued, "Pilote en pause : arrêtée avant l'envoi")
    if user.submit_mode == SubmitMode.validate:
        pipeline.transition(db, app, AppStatus.awaiting_validation, "En attente de ton signal")
    return {"actions": [], "stop": True, "status": app.status.value, "message": "Pilote en pause : candidature arrêtée avant l'envoi."}


def release_stale(db: Session, user: User, idle: bool = False) -> None:
    """Candidatures « en cours » abandonnées (Chrome fermé en plein dépôt…) : sans nouvelle depuis 5 minutes, ou tout de
    suite quand l'extension demande du travail (elle ne dépose qu'une candidature à la fois : celle-ci n'est plus suivie)."""
    limit = now() if idle else now() - STALE_APPLYING
    for app in db.scalars(select(Application).where(Application.user_id == user.id, Application.status == AppStatus.applying)).all():
        upd = app.updated_at if app.updated_at.tzinfo else app.updated_at.replace(tzinfo=limit.tzinfo)
        if upd < limit:
            interrupt(db, user, app, "tentative précédente abandonnée" if idle else "plus de nouvelles de l'extension")


BRAIN_REST = timedelta(minutes=15)


def brain_resting(db: Session, user: User) -> bool:
    """Claude a refusé (crédit épuisé, clé refusée) : l'extension n'ouvre plus d'onglets pour rien. Un seul essai
    toutes les 15 minutes ; dès qu'il réussit (crédit rechargé), les candidatures reprennent d'elles-mêmes."""
    if not pipeline.brain_issue(db, user.id):
        return False
    return bool(db.scalar(select(Event.id).where(Event.user_id == user.id, Event.kind == "status",
                                                or_(Event.message.like(f"{pipeline.SERVICE_PAUSED}%"), Event.message.like("Claude indisponible%")),
                                                Event.created_at >= now() - BRAIN_REST).limit(1)))


def next_job(db: Session, user: User, reads: bool = False) -> dict | None:
    """Prochaine tâche pour les mains : d'abord une candidature (reprises comprises), sinon une fiche à lire."""
    if user.paused:
        return None
    release_stale(db, user, idle=True)
    if brain_resting(db, user):
        return None
    from . import userkeys
    if not get_settings().fake_llm and not user.anthropic_key_enc and not userkeys.may_use_shared(user):
        return None                    # compte sans clé Claude : rien à faire tant qu'il n'en a pas ajouté une
    if sent_today(db, user.id) >= (user.daily_limit or get_settings().default_daily_limit):
        return read_job(db, user) if reads else None
    app = db.scalar(select(Application).where(Application.user_id == user.id, Application.status == AppStatus.queued)
                    .order_by(Application.updated_at).limit(1))
    if not app:
        return read_job(db, user) if reads else None
    pipeline.transition(db, app, AppStatus.applying, "Prise en charge par l'extension")
    url = form_url(app.proof.get("resume_url") or app.offer.url)
    # Nouvelle tentative : on repart du niveau le moins cher (règles sur les ATS connus, sinon Claude Haiku).
    app.proof = {**app.proof, "attempt_started": now().isoformat(), "tier": first_tier(url), "last_fp": ""}
    v3 = tuple(int(x) for x in re.findall(r"\d+", user.extension_version or "")[:3] or [0]) >= (3, 0, 0)
    mode = "screen" if v3 and get_settings().agent_mode == "screen" else "text"
    if mode == "screen":
        app.proof = {**app.proof, "tier": "screen"}
        _path(app, "screen")
    if mode == "screen":
        app.agent_session = None      # nouvelle tentative : nouvelle conversation
    return {"kind": "apply", "mode": mode, "application_id": app.id, "url": url, "company": app.offer.company, "title": app.offer.title,
            "files": {k: v for k, v in (("cv", app.tailored_cv_id or (user.profile.cv_document_id if user.profile else None)),
                                         ("letter", app.letter_id)) if v}}


def _context(user: User, app: Application, level: SiteLevel) -> dict:
    p = user.profile
    return {"candidate": pipeline.candidate_dict(user), "answers": (p.answers if p else {}) or {},
            "offer": {"title": app.offer.title, "company": app.offer.company, "url": app.offer.url},
            "letter_text": app.letter_text, "files_available": ["cv"] + (["letter"] if app.letter_id else []),
            "site_level": level.value, "submit_allowed": level == SiteLevel.auto,
            "previous_steps": app.agent_memory[-8:], "step": app.agent_steps}


def _stop(app: Application, status: str, message: str, keep_tab: bool = False) -> dict:
    return {"actions": [], "stop": True, "status": status, "message": message, "keep_tab": keep_tab}


def form_url(url: str) -> str:
    """Adresse du formulaire de candidature quand l'ATS la rend prévisible (évite la page de description,
    ses bannières et son bouton « Postuler » parfois invisible)."""
    u = url.split("#")[0].rstrip("/")
    if re.match(r"https://jobs\.(eu\.)?lever\.co/[^/]+/[0-9a-f-]{36}$", u):
        return u + "/apply"
    if re.match(r"https://jobs\.ashbyhq\.com/[^/]+/[0-9a-f-]{36}$", u):
        return u + "/application"
    return url


_TECH = re.compile(r"onglet|fen[êe]tre|piloter|je ne (parviens|réussis|trouve)|n'arrive pas|lien direct|me laisser reprendre|"
                   r"bloqu|bouton|redirig|page (ne|n')|chargement|iframe|pop-?up|cliquer|ouvrir le formulaire", re.I)


def technical(detail: str) -> bool:
    """Blocage de l'agent (onglet, bouton, page) et non question de recrutement : rien à mémoriser."""
    return bool(_TECH.search(detail or ""))


def _need_user(db: Session, user: User, app: Application, reason: str, detail: str, url: str) -> dict:
    if reason == "question" and technical(detail):
        reason = "blocked"
    app.needs_user_reason, app.needs_user_detail = reason, detail[:1000]
    app.proof = {**app.proof, "resume_url": url}
    pipeline.transition(db, app, AppStatus.needs_user, f"Intervention requise : {reason}", detail=detail[:300])
    pipeline.notify_needs_user(db, user, app)
    return _stop(app, "needs_user", {"login": "Ton e-mail est saisi : entre ton mot de passe dans cet onglet. CandiPilot reprend tout seul.",
                                     "captcha": "Fais la vérification dans cet onglet. CandiPilot reprend tout seul.",
                                     "question": f"Réponds à la question dans CandiPilot : {detail}",
                                     "blocked": f"Blocage : {detail}"}.get(reason, detail),
                 keep_tab=reason in ("login", "captcha"))


# ---------------------------------------------------------------- choix du « cerveau » à chaque étape
# Du moins cher au plus sûr : règles des ATS connus (gratuit) → Claude Haiku → Claude Sonnet → mode écran.
# On monte d'un cran dès qu'un niveau hésite, se trompe d'élément, ne fait plus avancer la page, ou veut envoyer
# un formulaire incomplet. Une fois monté, on y reste jusqu'à la fin de la tentative.
TIERS = ("rules", "fast", "smart", "screen")


def first_tier(url: str) -> str:
    return "rules" if ats_rules.supports(url) else "fast"


def can_switch_screen(user: User) -> bool:
    v = tuple(int(x) for x in re.findall(r"\d+", user.extension_version or "")[:3] or [0])
    return get_settings().agent_mode == "auto" and v >= (3, 1, 0)


def _path(app: Application, tier: str) -> None:
    path = list(app.proof.get("agent_path") or [])
    if not path or path[-1] != tier:
        app.proof = {**app.proof, "agent_path": (path + [tier])[-12:]}


def fingerprint(snapshot: dict) -> str:
    els = [(e.get("id"), e.get("value")) for e in snapshot.get("elements") or []]
    raw = json.dumps([snapshot.get("url", ""), els, (snapshot.get("text") or "")[:3000]], ensure_ascii=False)
    return hashlib.sha1(raw.encode()).hexdigest()[:16]


def _is_required(e: dict) -> bool:
    return bool(e.get("required")) or (e.get("label") or "").rstrip().endswith(("*", "✱"))


def empty_required(snapshot: dict, actions: list[dict]) -> list[dict]:
    """Champs obligatoires encore vides une fois les actions de l'étape faites."""
    done = {a.get("target") for a in actions or []}
    radios_ok = {e.get("name") for e in snapshot.get("elements") or [] if e.get("type") == "radio" and (e.get("value") or e.get("id") in done)}
    out = []
    for e in snapshot.get("elements") or []:
        if e.get("tag") not in ("input", "textarea", "select") or e.get("type") in ("submit", "button", "hidden", "password"):
            continue
        if e.get("type") == "radio" and e.get("name") in radios_ok:
            continue
        if _is_required(e) and not e.get("value") and e.get("id") not in done:
            out.append(e)
    return out


def hesitation(decision: dict, snapshot: dict, elements: dict) -> str:
    """Raison de ne pas suivre la décision d'un niveau économique (règles ou Haiku), sinon chaîne vide."""
    nxt, state = decision.get("next", "continue"), decision.get("page_state", "other")
    acts = decision.get("actions") or []
    if nxt in ("need_user", "give_up") and state not in ("login_required", "captcha"):
        return "hésite (question ou abandon)"
    if any(a.get("type") != "click_at" and a.get("target") not in elements for a in acts):
        return "élément introuvable"
    if nxt == "done":
        conf = ats_rules.norm(decision.get("confirmation_text") or "")[:60]
        if not conf or conf not in ats_rules.norm(snapshot.get("text") or ""):
            return "confirmation non vérifiée sur la page"
    if nxt == "submit":
        if decision.get("submit_target") not in elements:
            return "bouton d'envoi introuvable"
        if empty_required(snapshot, acts):
            return "champ obligatoire encore vide"
    if nxt == "continue" and not acts:
        return "aucune action"
    return ""


def _ask(db: Session, user: User, app: Application, ctx: dict, trimmed: dict, screenshot: str, model: str) -> dict:
    with usage.track(db, user.id, "agent", application_id=app.id):
        return brain_for(user).next_actions(ctx, trimmed, screenshot, model=model)


def _decide(db: Session, user: User, app: Application, level: SiteLevel, snapshot: dict, screenshot: str,
            elements: dict) -> tuple[dict, str]:
    s = get_settings()
    ctx, trimmed = _context(user, app, level), _trim(snapshot)
    tier = app.proof.get("tier") or first_tier(snapshot.get("url") or app.offer.url)
    if tier == "screen":
        tier = "smart"
    fp = fingerprint(trimmed)
    stalled = fp == app.proof.get("last_fp")
    app.proof = {**app.proof, "last_fp": fp}
    why = ""
    if screenshot:
        tier = "smart"                                    # Claude regarde la page : seul Sonnet reçoit la capture
    elif stalled and tier in ("rules", "fast"):
        why, tier = "la page n'avance plus", ("fast" if tier == "rules" else "smart")

    if tier == "rules":
        d = ats_rules.decide(ctx, trimmed)
        if d is not None and not (why := hesitation(d, trimmed, elements)):
            handoff = d.pop("handoff", False)
            app.proof = {**app.proof, "tier": "fast" if handoff else "rules"}
            _path(app, "rules")
            return d, "rules"
        why = why or "page hors des règles"
        tier = "fast"
    if tier == "fast" and s.model_agent == s.model_smart:
        tier = "smart"                     # même modèle aux deux niveaux : pas de second appel identique
    if tier == "fast":
        if why:
            pipeline.journal(db, user.id, "agent_step", f"Claude Haiku prend le relais : {why}", app.id, state="escalate", tier="fast")
        d = _ask(db, user, app, ctx, trimmed, "", s.model_agent)
        why = hesitation(d, trimmed, elements)
        if not why:
            app.proof = {**app.proof, "tier": "fast"}
            _path(app, "fast")
            return d, "fast"
        tier = "smart"
    if why:
        pipeline.journal(db, user.id, "agent_step", f"Claude Sonnet prend le relais : {why}", app.id, state="escalate", tier="smart")
    app.proof = {**app.proof, "tier": "smart"}
    _path(app, "smart")
    return _ask(db, user, app, ctx, trimmed, screenshot, s.model_smart), "smart"


def step(db: Session, user: User, app: Application, snapshot: dict) -> dict:
    if (p := paused_stop(db, user, app)):
        return p
    if app.status != AppStatus.applying:
        return _stop(app, app.status.value, "Cette candidature n'est plus en cours.")
    url = snapshot.get("url") or app.offer.url
    level = sites.level_for(db, user.id, url)
    app.agent_steps += 1
    if level == SiteLevel.forbidden:
        pipeline.transition(db, app, AppStatus.skipped, f"Site interdit : {sites.domain_of(url)}")
        return _stop(app, "skipped", "Site interdit dans ton registre.")
    if app.agent_steps > get_settings().agent_max_steps:
        app.error = "Trop d'étapes sans aboutir."
        pipeline.transition(db, app, AppStatus.failed, app.error)
        return _stop(app, "failed", app.error, keep_tab=True)

    started = app.proof.get("attempt_started")
    if started and now() > datetime.fromisoformat(started) + MAX_ATTEMPT:
        app.error = "La candidature a pris plus de 20 minutes sans aboutir : arrêtée pour ne pas tourner en rond."
        pipeline.transition(db, app, AppStatus.failed, app.error)
        return _stop(app, "failed", app.error, keep_tab=True)

    sig = snapshot.get("signals") or {}
    if sig.get("captcha"):
        return _need_user(db, user, app, "captcha", "Vérification anti-robot", url)

    screenshot = snapshot.pop("screenshot", "") or ""
    shot_w = int(snapshot.pop("screenshot_w", 0) or 0)
    can_see = "screenshot" in (snapshot.get("capabilities") or [])
    vision_used = int(app.proof.get("vision_calls", 0))
    if screenshot:
        app.proof = {**app.proof, "vision_calls": vision_used + 1}
    elements = {e["id"]: e for e in snapshot.get("elements") or [] if e.get("id")}
    decision, tier = _decide(db, user, app, level, snapshot, screenshot, elements)
    state, nxt = decision.get("page_state", "other"), decision.get("next", "continue")
    stuck_again = bool(app.agent_memory) and app.agent_memory[-1].get("url") == url[:200] \
        and app.agent_memory[-1].get("idle") and not decision.get("actions") and nxt == "continue"
    app.agent_memory = (app.agent_memory + [{"step": app.agent_steps, "url": url[:200], "state": state, "next": nxt,
                                             "idle": not decision.get("actions"), "vision": bool(screenshot),
                                             "thought": (decision.get("thought") or "")[:200]}])[-12:]
    pipeline.journal(db, user.id, "agent_step", decision.get("thought", ""), app.id, state=state, next=nxt, url=url[:300],
                     vision=bool(screenshot), tier=tier)

    # Perdu même avec Claude Sonnet : on passe au mode écran (vraie souris, vrai clavier) si l'extension le permet.
    lost = state not in VISION_STATES and ((nxt in ("need_user", "give_up") and not decision.get("actions")) or stuck_again)
    if lost and can_switch_screen(user) and (vision_used >= 1 or not can_see):
        app.agent_session = None
        app.proof = {**app.proof, "tier": "screen"}
        _path(app, "screen")
        pipeline.journal(db, user.id, "agent_step", "Passage au mode écran", app.id, state="screen", tier="screen")
        return {"actions": [], "stop": False, "status": "applying", "switch": "screen",
                "message": "Je passe en mode écran pour finir cette page."}

    # Perdu sur la page (élément introuvable, rien à faire) : avant de solliciter le candidat, Claude regarde la page.
    if (not screenshot and can_see and vision_used < MAX_VISION and state not in VISION_STATES
            and ((nxt in ("need_user", "give_up") and not decision.get("actions")) or stuck_again)):
        return {"actions": [], "stop": False, "status": "applying", "need_screenshot": True,
                "message": "Je regarde la page pour trouver comment continuer."}

    if state == "captcha":
        return _need_user(db, user, app, "captcha", "Vérification anti-robot", url)

    actions, final_click = [], None
    for a in decision.get("actions") or []:
        if a.get("type") == "click_at":
            if screenshot and shot_w and isinstance(a.get("x"), int) and isinstance(a.get("y"), int):
                actions.append({"type": "click_at", "x": a["x"], "y": a["y"], "w": shot_w})
            continue
        el = elements.get(a.get("target", ""))
        if not el:
            continue
        if a.get("type") in ("fill", "select") and (el.get("type") in PASSWORD_TYPES):
            continue                                    # jamais de mot de passe
        if a.get("type") == "upload" and a.get("file") not in ("cv", "letter"):
            continue
        if a.get("type") == "click" and FINAL_SUBMIT.search(el.get("text", "")):
            final_click = el["id"]                      # un envoi déguisé en clic passe par la règle d'envoi
            continue
        actions.append({k: a[k] for k in ("type", "target", "value", "file") if k in a})

    if state == "login_required" or (sig.get("password") and nxt != "done"):
        # Seuls les champs e-mail / identifiant sont remplis ; le mot de passe reste à l'utilisateur.
        safe = [a for a in actions if a["type"] == "fill" and elements[a["target"]].get("type") in ("email", "text")]
        return {**_need_user(db, user, app, "login", f"Connexion requise sur {sites.domain_of(url)}", url), "actions": safe,
                "watch_login": True}
    if nxt == "need_user":
        q = decision.get("question_for_user") or "Information manquante"
        return {**_need_user(db, user, app, "question", q, url), "actions": actions}
    if nxt == "give_up":
        if state == "expired":
            pipeline.transition(db, app, AppStatus.skipped, "Offre expirée ou pourvue")
            return _stop(app, "skipped", "Offre expirée.")
        app.error = decision.get("thought") or "L'agent n'a pas trouvé comment postuler."
        pipeline.transition(db, app, AppStatus.failed, app.error)
        return _stop(app, "failed", app.error, keep_tab=True)
    if nxt == "done":
        text = (decision.get("confirmation_text") or "").strip()
        app.proof = {**app.proof, "url": url, "confirmation_text": text[:1000], "at": now().isoformat()}
        if text:
            pipeline.transition(db, app, AppStatus.submitted, "Envoyée (confirmation lue)")
            pipeline.after_submitted(db, user, app)
            pipeline.notify_submitted(db, user, app, text)
            return {**_stop(app, "submitted", "Envoyée."), "capture_proof": True}
        pipeline.transition(db, app, AppStatus.uncertain, "Fin sans confirmation lisible")
        return _stop(app, "uncertain", "Envoi probable, sans preuve claire.", keep_tab=True)

    submit_target = decision.get("submit_target") if nxt == "submit" else final_click
    if submit_target and submit_target in elements:
        if level == SiteLevel.auto:
            pipeline.journal(db, user.id, "submit_click", "Envoi final", app.id, url=url[:300])
            return {"actions": actions + [{"type": "click", "target": submit_target}], "stop": False,
                    "status": "applying", "message": "Envoi…"}
        app.proof = {**app.proof, "resume_url": url}
        pipeline.transition(db, app, AppStatus.prefilled, f"Pré-remplie : {sites.domain_of(url)} n'autorise pas l'envoi automatique")
        pipeline.notify_prefilled(db, user, app)
        return {"actions": actions, "stop": True, "status": "prefilled", "keep_tab": True, "highlight": submit_target,
                "message": "Formulaire rempli : vérifie puis clique « Envoyer ». CandiPilot détectera la confirmation."}
    return {"actions": actions, "stop": False, "status": "applying", "message": decision.get("thought", "")}


def watch(db: Session, user: User, app: Application, snapshot: dict) -> dict:
    """Site « prefill » : l'extension surveille l'onglet après le clic de l'utilisateur, pour lire la confirmation.
    Elle envoie la page toutes les 4 secondes : Claude (Haiku) n'est consulté que si la page a changé, et pas du tout
    quand la phrase de confirmation est reconnue directement."""
    if app.status != AppStatus.prefilled:
        return _stop(app, app.status.value, "")
    trimmed = _trim(snapshot)
    raw = snapshot.get("text") or ""
    text = next((l.strip() for l in raw.splitlines() if ats_rules.CONFIRM.search(ats_rules.norm(l))), "")
    if not text:
        fp = fingerprint(trimmed)
        if fp == app.proof.get("watch_fp"):
            return {"actions": [], "stop": False, "status": "prefilled", "wait": True}
        app.proof = {**app.proof, "watch_fp": fp}
        with usage.track(db, user.id, "watch", application_id=app.id):
            decision = brain_for(user).next_actions(_context(user, app, SiteLevel.prefill) | {"mode": "watch_confirmation"}, trimmed,
                                                model=get_settings().model_agent)
        cand = (decision.get("confirmation_text") or "").strip()
        if decision.get("next") == "done" and cand and ats_rules.norm(cand)[:60] in ats_rules.norm(raw):
            text = cand
    if text:
        app.proof = {**app.proof, "url": snapshot.get("url", ""), "confirmation_text": text[:1000], "at": now().isoformat()}
        pipeline.transition(db, app, AppStatus.submitted, "Envoyée par l'utilisateur (confirmation lue)")
        pipeline.after_submitted(db, user, app)
        return {**_stop(app, "submitted", "Envoyée."), "capture_proof": True}
    return {"actions": [], "stop": False, "status": "prefilled", "wait": True}


def _trim(snapshot: dict) -> dict:
    """Limite la taille de ce qui est envoyé à Claude (coût) et retire les valeurs des champs mot de passe."""
    els = []
    for e in (snapshot.get("elements") or [])[:150]:
        e = dict(e)
        if e.get("type") in PASSWORD_TYPES:
            e["value"] = "***" if e.get("value") else ""
        if isinstance(e.get("options"), list):
            e["options"] = e["options"][:60]
        els.append(e)
    return {"url": snapshot.get("url", ""), "title": snapshot.get("title", ""), "text": (snapshot.get("text") or "")[:5000],
            "elements": els, "signals": snapshot.get("signals") or {}}


def resume(db: Session, user: User, app: Application, answer: str = "") -> None:
    """Après une intervention de l'utilisateur (connexion faite, CAPTCHA passé, question répondue)."""
    if app.status == AppStatus.needs_user and app.needs_user_reason == "question" and answer.strip() \
            and not technical(app.needs_user_detail):
        p = user.profile
        p.answers = {**(p.answers or {}), app.needs_user_detail: answer.strip()}   # réutilisée ensuite
    if app.status in (AppStatus.needs_user, AppStatus.prefilled, AppStatus.uncertain, AppStatus.failed):
        app.needs_user_reason, app.needs_user_detail, app.agent_steps = "", "", 0
        pipeline.transition(db, app, AppStatus.queued, "Relancée après intervention")


def resume_here(db: Session, user: User, app: Application) -> dict | None:
    """L'extension a vu l'obstacle disparaître (connexion faite, vérification passée) : on continue dans le même onglet."""
    if app.status != AppStatus.needs_user or app.needs_user_reason not in ("login", "captcha"):
        return None
    app.needs_user_reason, app.needs_user_detail = "", ""
    app.proof = {**app.proof, "attempt_started": now().isoformat()}
    pipeline.transition(db, app, AppStatus.applying, "Reprise automatique après intervention")
    return {"application_id": app.id, "url": form_url(app.proof.get("resume_url") or app.offer.url), "company": app.offer.company,
            "title": app.offer.title, "files": {k: v for k, v in (("cv", app.tailored_cv_id or (user.profile.cv_document_id if user.profile else None)),
                                                                     ("letter", app.letter_id)) if v}}


def user_confirmed_sent(db: Session, user: User, app: Application) -> None:
    """L'utilisateur déclare avoir envoyé. Sur un formulaire qu'il vient de soumettre : « à vérifier » tant que la
    confirmation n'est pas lue. Sur une candidature « à vérifier » : il confirme, la preuve porte sa déclaration."""
    if app.status in (AppStatus.prefilled, AppStatus.needs_user):
        pipeline.transition(db, app, AppStatus.uncertain, "Envoi déclaré par l'utilisateur, à confirmer")
    elif app.status == AppStatus.uncertain:
        app.proof = {**app.proof, "declared_by_user": True, "at": now().isoformat()}
        pipeline.transition(db, app, AppStatus.submitted, "Envoi confirmé par l'utilisateur")


def open_for_user(db: Session, user: User) -> list[Application]:
    return db.scalars(select(Application).where(Application.user_id == user.id, or_(
        Application.status == AppStatus.needs_user, Application.status == AppStatus.prefilled))).all()
