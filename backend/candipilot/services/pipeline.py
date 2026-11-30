"""Orchestration : découverte → analyse (matching) → préparation (CV + lettre) → file d'envoi.

Chaque étape est une tâche de fond idempotente exécutée par le worker. La machine à états (AppStatus)
est la seule source de vérité ; Claude propose, ces règles déterministes autorisent.
"""
from __future__ import annotations

import logging
import re
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import (AppStatus, Application, Document, Event, Offer, SiteLevel, SubmitMode, User, now)
from . import discovery, documents, notify, queue, sites, usage
from .brain import BrainUnavailable, brain_for

log = logging.getLogger("candipilot.pipeline")


# ---------------------------------------------------------------- journal et transitions

def journal(db: Session, user_id: int, kind: str, message: str, application_id: int | None = None, **data) -> None:
    db.add(Event(user_id=user_id, application_id=application_id, kind=kind, message=message[:2000], data=data))


ALLOWED = {
    AppStatus.matched: {AppStatus.preparing, AppStatus.skipped},
    AppStatus.preparing: {AppStatus.queued, AppStatus.awaiting_validation, AppStatus.failed, AppStatus.skipped},
    AppStatus.awaiting_validation: {AppStatus.queued, AppStatus.skipped},
    AppStatus.queued: {AppStatus.applying, AppStatus.skipped, AppStatus.awaiting_validation},
    AppStatus.applying: {AppStatus.applying, AppStatus.needs_user, AppStatus.prefilled, AppStatus.submitted,
                         AppStatus.uncertain, AppStatus.failed, AppStatus.skipped, AppStatus.queued},
    AppStatus.needs_user: {AppStatus.queued, AppStatus.applying, AppStatus.skipped, AppStatus.submitted, AppStatus.failed},
    AppStatus.prefilled: {AppStatus.applying, AppStatus.submitted, AppStatus.uncertain, AppStatus.skipped, AppStatus.queued},
    AppStatus.uncertain: {AppStatus.submitted, AppStatus.failed, AppStatus.queued, AppStatus.skipped},
    AppStatus.failed: {AppStatus.queued, AppStatus.skipped},
    AppStatus.submitted: set(),
    AppStatus.skipped: {AppStatus.queued},
}


class TransitionError(ValueError):
    pass


def transition(db: Session, app: Application, to: AppStatus, message: str = "", **data) -> None:
    if to != app.status and to not in ALLOWED[app.status]:
        raise TransitionError(f"Transition interdite : {app.status.value} → {to.value}")
    frm = app.status
    app.status = to
    if to == AppStatus.submitted:
        app.submitted_at = now()
    journal(db, app.user_id, "status", message or f"{frm.value} → {to.value}", app.id, frm=frm.value, to=to.value, **data)


# ---------------------------------------------------------------- données du candidat transmises à Claude

def candidate_dict(user: User) -> dict:
    p = user.profile
    return {"first_name": p.first_name, "last_name": p.last_name, "email": p.contact_email or user.email, "phone": p.phone,
            "city": p.city, "linkedin_url": p.linkedin_url, "availability": p.availability} if p else {"email": user.email}


def prefs_dict(user: User) -> dict:
    p = user.preferences
    if not p:
        return {}
    return {"jobs": p.jobs, "locations": p.locations, "contracts": p.contracts, "exclusions": p.exclusions,
            "start_date": p.start_date, "min_score": p.min_score, "reasons_lang": getattr(user, "lang", "fr") or "fr"}


def offer_dict(o: Offer) -> dict:
    return {"title": o.title, "company": o.company, "location": o.location, "contract": o.contract,
            "remote": o.remote, "description": (o.description or "")[:6000], "url": o.url}


# ---------------------------------------------------------------- 1. découverte

BROWSER_READ_SOURCES = {"wttj"}     # sites qui refusent leurs fiches aux serveurs : lues par l'extension
READ_WAIT = timedelta(hours=24)


def needs_read(o: Offer) -> bool:
    return o.source in BROWSER_READ_SOURCES and not o.description and o.score is None

MAX_NEW_PER_RUN = 80  # au-delà, les offres restantes reviennent à la recherche suivante
_terms_cache: dict[tuple, list[str]] = {}


def search_terms(jobs: list[str], user: User | None = None) -> list[str]:
    """Métiers visés + intitulés équivalents (français et anglais) proposés par Claude, mis en cache.
    Si Claude ne répond pas, on garde les métiers tels que saisis : la recherche continue."""
    key = tuple(sorted(j.strip().lower() for j in jobs if j.strip()))
    if key not in _terms_cache:
        terms = list(key)
        try:
            terms += [t.strip().lower() for t in brain_for(user).search_terms(list(key)) if t.strip()]
        except BrainUnavailable:
            raise   # la tâche attendra le retour de Claude plutôt que de trier avec des termes incomplets
        except Exception as e:  # noqa: BLE001
            logging.getLogger("candipilot.pipeline").warning("termes de recherche : %s", e)
            return list(key)
        _terms_cache[key] = sorted(set(terms))
        logging.getLogger("candipilot.pipeline").info("termes de recherche : %s", ", ".join(_terms_cache[key]))
    return _terms_cache[key]


# Ce que voit l'exploitant de CandiPilot (jamais l'utilisateur : le fournisseur d'IA ne le concerne pas).
BRAIN_ISSUE_TEXT = {
    "credit": "Crédit Anthropic épuisé : recharger sur console.anthropic.com (Billing). Analyses et dépôts reprennent seuls ensuite.",
    "key": "Clé Anthropic refusée : vérifier ANTHROPIC_API_KEY sur Render.",
    "model": "Modèle Claude configuré indisponible : vérifier CANDIPILOT_MODEL_* sur Render.",
}
# Ce que voit l'utilisateur.
SERVICE_PAUSED = "Service momentanément indisponible"
BRAIN_ISSUE_PUBLIC = (f"{SERVICE_PAUSED} : analyses et candidatures reprennent automatiquement dès son retour. "
                      "Rien n'est perdu, tu n'as rien à faire.")
# Comptes qui paient avec leur propre clé Claude (ou qui doivent en ajouter une) : la cause les concerne, on la dit.
NOKEY_TEXT = ("Ajoute ta clé Claude dans Réglages, rubrique « Clé Claude », pour lancer l'analyse des offres et les "
              "candidatures. Rien n'est perdu : tout reprend dès qu'elle est enregistrée.")
OWN_KEY_TEXT = {
    "credit": "Ta clé Claude n'a plus de crédit : recharge-la dans ta console Anthropic. Tout reprend ensuite tout seul.",
    "key": "Ta clé Claude est refusée par Anthropic : remplace-la dans Réglages, rubrique « Clé Claude ».",
}


def is_admin(user: User) -> bool:
    return user.email.lower() in {e.strip().lower() for e in get_settings().admin_emails.split(",") if e.strip()}


def flag_brain_issue(db: Session, user_id: int, cause: str) -> None:
    """Un seul signalement par heure : journal (lu par le tableau de bord) et alerte aux exploitants."""
    since = now() - timedelta(hours=1)
    if db.scalar(select(Event.id).where(Event.user_id == user_id, Event.kind == "brain_issue", Event.created_at >= since)):
        return
    user = db.get(User, user_id)
    own = bool(user and user.anthropic_key_enc)
    if cause == "nokey" or (own and cause in OWN_KEY_TEXT):     # l'affaire du compte, pas de l'exploitant : pas d'alerte
        journal(db, user_id, "brain_issue", NOKEY_TEXT if cause == "nokey" else OWN_KEY_TEXT[cause], cause=cause, own=own)
        return
    journal(db, user_id, "brain_issue", BRAIN_ISSUE_PUBLIC, cause=cause)
    detail = BRAIN_ISSUE_TEXT.get(cause, "Claude indisponible.")
    logging.getLogger("candipilot.ops").critical("ALERTE EXPLOITANT : %s", detail)
    if not db.scalar(select(Event.id).where(Event.kind == "ops_alert", Event.created_at >= since)):
        db.add(Event(user_id=user_id, kind="ops_alert", message=detail, data={"cause": cause}))
        for admin in db.scalars(select(User).where(func.lower(User.email).in_(
                [e.strip().lower() for e in get_settings().admin_emails.split(",") if e.strip()]))).all():
            notify.send(db, admin, "ops_alert", "CandiPilot : action exploitant requise", detail)


def brain_issue(db: Session, user_id: int, admin: bool = False) -> str:
    """Message à afficher si l'analyse a échoué récemment et qu'aucune n'a réussi depuis (cause détaillée pour l'exploitant)."""
    last = db.scalar(select(Event).where(Event.user_id == user_id, Event.kind == "brain_issue",
                                         Event.created_at >= now() - timedelta(hours=2)).order_by(Event.id.desc()).limit(1))
    if not last:
        return ""
    if db.scalar(select(Event.id).where(Event.user_id == user_id, Event.kind == "match", Event.id > last.id).limit(1)):
        return ""
    # Clé Claude ajoutée ou remplacée depuis : l'ancien blocage ne vaut plus (l'analyse repart avec la nouvelle clé).
    if db.scalar(select(Event.id).where(Event.user_id == user_id, Event.kind == "account", Event.message.like("Clé Claude%"),
                                        Event.id > last.id).limit(1)):
        return ""
    data = last.data or {}
    if data.get("cause") == "nokey":
        return NOKEY_TEXT
    if data.get("own") and data.get("cause") in OWN_KEY_TEXT:
        return OWN_KEY_TEXT[data["cause"]]
    if admin:
        return "Exploitant : " + BRAIN_ISSUE_TEXT.get((last.data or {}).get("cause", ""), "Claude indisponible.")
    return BRAIN_ISSUE_PUBLIC


def run_discover(db: Session, user: User, sources: list[dict] | None = None) -> dict:
    prefs = prefs_dict(user)
    if not prefs.get("jobs"):
        return {"found": 0, "new": 0, "errors": ["Aucun métier ciblé."]}
    known = set(db.scalars(select(Offer.url).where(Offer.user_id == user.id)))
    gone = [e.data or {} for e in db.scalars(select(Event).where(Event.user_id == user.id, Event.kind == "offer_removed"))]
    removed = {g.get("fp") for g in gone}          # offres retirées par l'utilisateur : jamais réimportées
    known |= {g.get("url") for g in gone if g.get("url")}
    stats: list[dict] = []
    with usage.track(db, user.id, "terms"):
        terms = search_terms(prefs["jobs"], user)
    postings, errors = discovery.search_all(prefs, get_settings(), sources, terms, known, stats)
    new = 0
    for p in postings:
        if new >= MAX_NEW_PER_RUN:
            break
        fp = discovery.fingerprint(p)
        if fp in removed or db.scalar(select(Offer.id).where(Offer.user_id == user.id, Offer.fingerprint == fp)):
            continue
        o = Offer(user_id=user.id, source=p.source, ref=p.ref, url=p.url, title=p.title[:300], company=p.company[:200],
                  location=p.location[:200], contract=p.contract[:60], remote=p.remote, description=p.description,
                  published_at=p.published_at[:40], fingerprint=fp)
        db.add(o)
        try:
            with db.begin_nested():
                db.flush()
        except IntegrityError:
            continue
        new += 1
        if p.extra.get("read_in_browser"):
            continue        # l'extension lit d'abord la fiche (agent.read_job), puis l'analyse est lancée
        queue.enqueue(db, "match", {"offer_id": o.id}, user.id, dedupe_key=f"match:{o.id}")
    # Offres déjà trouvées mais jamais analysées (Claude indisponible, tâche échouée) : on les reprend.
    # Une offre qui attend sa lecture par l'extension depuis plus de READ_WAIT est analysée sur son intitulé.
    waited = now() - READ_WAIT
    for o in db.scalars(select(Offer).where(Offer.user_id == user.id, Offer.score.is_(None)).limit(4 * MAX_NEW_PER_RUN)).all():
        if needs_read(o) and o.created_at.replace(tzinfo=o.created_at.tzinfo or waited.tzinfo) > waited:
            continue
        queue.enqueue(db, "match", {"offer_id": o.id}, user.id, dedupe_key=f"match:{o.id}")
    journal(db, user.id, "discover", f"{len(postings)} offres lues, {new} nouvelles", found=len(postings), new=new, errors=errors,
            sources=stats)
    return {"found": len(postings), "new": new, "errors": errors}


# ---------------------------------------------------------------- 2. analyse

_FOREIGN = re.compile(r"\b(usa|united states|u\.s\.|new york|san francisco|chicago|texas|california|seattle|boston|austin|"
                      r"canada|toronto|montreal|mexico|brazil|united kingdom|\buk\b|england|london|dublin|ireland|"
                      r"germany|deutschland|berlin|munich|spain|madrid|barcelona|italy|milan|netherlands|amsterdam|"
                      r"belgium|brussels|portugal|lisbon|switzerland|zurich|geneva|poland|warsaw|sweden|stockholm|"
                      r"denmark|copenhagen|norway|finland|india|bangalore|singapore|japan|tokyo|china|australia|sydney|"
                      r"dubai|israel|tel aviv|emea remote|apac|latam|s[aã]o paulo|menlo park|bellevue|redmond|los angeles|"
                      r"atlanta|denver|miami|hong kong|shanghai|beijing|seoul|mumbai|bengaluru|hyderabad|manila|porto|"
                      r"prague|budapest|bucharest|vienna|luxembourg|frankfurt|hamburg|oslo|helsinki|athens|istanbul|"
                      r"cairo|nairobi|lagos|johannesburg|buenos aires|bogot[aá]|montr[eé]al|vancouver)\b"
                      r"|\bus-[a-z]{2}\b|,\s*us\b", re.I)
_FRANCE = re.compile(r"\b(france|paris|lyon|marseille|lille|toulouse|nantes|bordeaux|nice|strasbourg|rennes|montpellier|"
                     r"grenoble|la défense|ile-de-france|île-de-france|fr)\b", re.I)


def _abroad(location: str) -> bool:
    """Vrai si l'offre est clairement hors de France (et ne mentionne aucun lieu français)."""
    return bool(_FOREIGN.search(location)) and not _FRANCE.search(location)


def prefilter(prefs: dict, o: Offer) -> str:
    """Critères stricts vérifiés sans IA (économise les appels). Renvoie la raison du rejet, sinon ''."""
    text = f"{o.title} {o.company} {o.description}".lower()
    for ex in prefs.get("exclusions") or []:
        if ex and ex.lower() in f"{o.title} {o.company}".lower():
            return f"Exclusion : {ex}"
    contracts = [c.lower() for c in prefs.get("contracts") or []]
    if contracts and o.contract:
        oc = o.contract.lower()
        aliases = {"stage": ("stage", "intern"), "alternance": ("alternance", "apprenti", "work-study"),
                   "cdi": ("cdi", "permanent", "full"), "cdd": ("cdd", "temporary", "fixed"), "freelance": ("freelance", "contract")}
        if not any(any(a in oc for a in aliases.get(c, (c,))) for c in contracts):
            return f"Contrat {o.contract} hors critères"
    locs = [l.lower() for l in prefs.get("locations") or []]
    if locs and o.location and "france" in locs and _abroad(o.location) and not o.remote:
        return f"Lieu {o.location} hors de France"
    if locs and o.location and "france" not in locs:
        remote_ok = any(l in ("télétravail", "teletravail", "remote") for l in locs) and (o.remote or "remote" in text)
        if not remote_ok and not any(l in o.location.lower() for l in locs):
            return f"Lieu {o.location} hors critères"
    return ""


def _matches_today(db: Session, user_id: int) -> int:
    since = now() - timedelta(days=1)
    return db.scalar(select(func.count(Event.id)).where(Event.user_id == user_id, Event.kind == "match",
                                                         Event.created_at >= since)) or 0


def run_match(db: Session, user: User, offer: Offer) -> Application | None:
    prefs = prefs_dict(user)
    reason = prefilter(prefs, offer)
    if not reason and offer.source != "manual" and prefs.get("jobs") \
            and not discovery.title_matcher(search_terms(prefs["jobs"], user))(offer.title):
        reason = "Intitulé hors des métiers visés"
    if reason:
        offer.score, offer.score_reasons = 0, {"reasons": [], "gaps": [reason], "dealbreaker": reason}
        return None
    if _matches_today(db, user.id) >= get_settings().llm_daily_matches:
        queue.enqueue(db, "match", {"offer_id": offer.id}, user.id, dedupe_key=f"match:{offer.id}:later", delay_s=6 * 3600)
        return None
    with usage.track(db, user.id, "match", offer_id=offer.id):
        res = brain_for(user).match(candidate_dict(user) | {"cv": (user.profile.cv_text if user.profile else "")[:6000]},
                                prefs, offer_dict(offer))
    offer.score = max(0, min(100, int(res.get("score", 0))))
    offer.score_reasons = {k: res.get(k) for k in ("reasons", "gaps", "dealbreaker")}
    journal(db, user.id, "match", f"{offer.title} · {offer.company} : {offer.score}/100", offer_id=offer.id)
    if res.get("dealbreaker") or offer.score < (prefs.get("min_score") or 70):
        return None
    app = Application(user_id=user.id, offer_id=offer.id, status=AppStatus.matched)
    db.add(app)
    db.flush()
    journal(db, user.id, "status", f"Retenue ({offer.score}/100)", app.id, to="matched")
    queue.enqueue(db, "prepare", {"application_id": app.id}, user.id, dedupe_key=f"prepare:{app.id}")
    return app


# ---------------------------------------------------------------- 3. préparation

def run_prepare(db: Session, user: User, app: Application) -> None:
    if app.status != AppStatus.matched:
        return
    offer, prof = app.offer, user.profile
    if not prof or not prof.cv_text:
        journal(db, user.id, "blocked", "CV manquant : ajoute ton CV pour lancer les candidatures.", app.id)
        return
    transition(db, app, AppStatus.preparing, "Préparation du CV et de la lettre")
    level = sites.level_for(db, user.id, offer.url)
    app.site_level = level.value
    if level == SiteLevel.forbidden:
        transition(db, app, AppStatus.skipped, f"Site interdit dans le registre : {sites.domain_of(offer.url)}")
        return
    brain, cand, od = brain_for(user), candidate_dict(user), offer_dict(offer)
    with usage.track(db, user.id, "cv", application_id=app.id):
        raw_cv = brain.tailor_cv(prof.cv_text, od)
    tailored, warnings = documents.guard_cv(raw_cv, prof.cv_text)
    app.cv_warnings = warnings
    if tailored.get("experiences") or tailored.get("education"):
        pdf = documents.render_cv(tailored, cand)
        doc = Document(user_id=user.id, kind="tailored_cv", filename=f"CV_{cand.get('last_name') or 'candidat'}_{offer.company}.pdf"[:250],
                       content=pdf)
        db.add(doc)
        db.flush()
        app.tailored_cv_id = doc.id
    # Sinon (CV d'origine illisible pour Claude) : le CV de référence est envoyé tel quel.
    with usage.track(db, user.id, "letter", application_id=app.id):
        app.letter_text = brain.write_letter(cand, prof.cv_text, prof.letter_template, od)
    letter = Document(user_id=user.id, kind="letter", filename=f"Lettre_{cand.get('last_name') or 'candidat'}_{offer.company}.pdf"[:250],
                      content=documents.render_letter(app.letter_text, cand, od))
    db.add(letter)
    db.flush()
    app.letter_id = letter.id
    if user.submit_mode == SubmitMode.validate and not (app.proof or {}).get("chosen"):
        transition(db, app, AppStatus.awaiting_validation, "Prête : en attente de ta validation")
    else:
        transition(db, app, AppStatus.queued, "Prête : en file d'envoi")


def validate(db: Session, user: User, app: Application) -> None:
    transition(db, app, AppStatus.queued, "Lancée par ton signal")
    user.paused = False


def apply_to_offers(db: Session, user: User, offer_ids: list[int]) -> dict:
    """Postuler à des offres choisies par l'utilisateur (sélection multiple). Le choix vaut signal :
    dossier prêt → part ; sans candidature → dossier préparé puis envoyé, même sous le seuil d'exigence."""
    out = {"launched": 0, "preparing": 0, "already": 0}
    offers = db.scalars(select(Offer).where(Offer.user_id == user.id, Offer.id.in_(offer_ids or [0]))).all()
    for offer in offers:
        app = db.scalar(select(Application).where(Application.offer_id == offer.id))
        if app is None:
            app = Application(user_id=user.id, offer_id=offer.id, status=AppStatus.matched, proof={"chosen": True})
            db.add(app)
            db.flush()
            journal(db, user.id, "status", "Choisie par toi : dossier en préparation", app.id, to="matched")
            queue.enqueue(db, "prepare", {"application_id": app.id}, user.id, dedupe_key=f"prepare:{app.id}")
            out["preparing"] += 1
        elif app.status == AppStatus.awaiting_validation:
            transition(db, app, AppStatus.queued, "Lancée par ton signal")
            out["launched"] += 1
        elif app.status in (AppStatus.matched, AppStatus.preparing):
            app.proof = {**(app.proof or {}), "chosen": True}
            out["preparing"] += 1
        else:
            out["already"] += 1
    if out["launched"] or out["preparing"]:
        user.paused = False
    return out


def hold_queued(db: Session, user: User) -> int:
    """Passage en « je donne le signal » : ce qui attendait l'extension revient en attente du signal."""
    apps = db.scalars(select(Application).where(Application.user_id == user.id, Application.status == AppStatus.queued)).all()
    for a in apps:
        transition(db, a, AppStatus.awaiting_validation, "En attente de ton signal")
    return len(apps)


def launch(db: Session, user: User, ids: list[int] | None = None) -> int:
    """Le signal : les candidatures prêtes (toutes, ou celles choisies) partent ; le pilote est relancé."""
    q = select(Application).where(Application.user_id == user.id, Application.status == AppStatus.awaiting_validation)
    if ids:
        q = q.where(Application.id.in_(ids))
    apps = db.scalars(q).all()
    for a in apps:
        transition(db, a, AppStatus.queued, "Lancée par ton signal")
    user.paused = False
    return len(apps)


# ---------------------------------------------------------------- notifications d'état

def notify_needs_user(db: Session, user: User, app: Application) -> None:
    o = app.offer
    dom = sites.domain_of(app.proof.get("resume_url") or o.url)
    from . import i18n
    en = i18n.lang_of(user) == "en"
    d = app.needs_user_detail
    texts = ({"login": f"{dom} asks you to sign in for your application at {o.company}. Your email is already typed in: "
                       f"only your password is left, in the open tab. The application then resumes by itself.",
              "captcha": f"An anti-robot check is blocking your application at {o.company}. Do it, and I'll resume.",
              "blocked": f"I'm stuck on the {o.company} application: {d} You can try again or dismiss the job.",
              "question": f"The {o.company} form asks a question I have no answer to: “{d}”."} if en else
             {"login": f"{dom} demande une connexion pour ta candidature chez {o.company}. Ton e-mail est déjà saisi : "
                       f"il ne reste que ton mot de passe, dans l'onglet ouvert. La candidature reprend toute seule ensuite.",
              "captcha": f"Une vérification anti-robot bloque ta candidature chez {o.company}. Fais-la, je reprends ensuite.",
              "blocked": f"Je suis bloqué sur la candidature {o.company} : {d} Tu peux réessayer ou écarter l'offre.",
              "question": f"Le formulaire {o.company} pose une question à laquelle je n'ai pas de réponse : « {d} »."})
    notify.send(db, user, "needs_user", f"CandiPilot: action needed ({o.company})" if en else f"CandiPilot : action requise ({o.company})",
                texts.get(app.needs_user_reason, d or ("Action needed." if en else "Intervention requise.")),
                f"{get_settings().public_url}/#/candidatures/{app.id}", app.id,
                company=o.company, title=o.title, reason=app.needs_user_reason)


def notify_submitted(db: Session, user: User, app: Application, proof_text: str) -> None:
    from . import i18n
    o = app.offer
    notify.send(db, user, "submitted", i18n.pick(user, f"Candidature envoyée : {o.company}", f"Application sent: {o.company}"),
                i18n.pick(user, f"{o.title} chez {o.company}. Preuve : « {proof_text[:160]} »",
                          f"{o.title} at {o.company}. Proof: “{proof_text[:160]}”"),
                f"{get_settings().public_url}/#/candidatures/{app.id}", app.id, company=o.company, title=o.title)


def notify_prefilled(db: Session, user: User, app: Application) -> None:
    from . import i18n
    o = app.offer
    notify.send(db, user, "prefilled", i18n.pick(user, f"À toi de cliquer : {o.company}", f"Your turn to click: {o.company}"),
                i18n.pick(user, f"Le formulaire {o.title} est rempli. Vérifie et clique « Envoyer » dans l'onglet ouvert.",
                          f"The {o.title} form is filled in. Check it and click “Send” in the open tab."),
                f"{get_settings().public_url}/#/candidatures/{app.id}", app.id, company=o.company, title=o.title)


def after_submitted(db: Session, user: User, app: Application) -> None:
    """Suites d'une candidature confirmée : ligne du suivi personnel (Google Sheet) si un lien est configuré."""
    from . import tracker
    tracker.record(db, user, app)
