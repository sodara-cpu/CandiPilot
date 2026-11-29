"""Mode « écran » : Claude voit l'onglet (captures) et agit à la souris et au clavier, comme Claude in Chrome.

Le serveur tient la conversation de chaque candidature (`Application.agent_session`). À chaque tour, l'extension
envoie une capture, l'URL, le texte et la liste positionnée des éléments interactifs, ainsi que le résultat des
actions du tour précédent ; Claude répond par des actions (outil computer) que l'extension exécute avec de vrais
évènements souris/clavier. Les garde-fous restent ici et dans l'extension : jamais de mot de passe, pas d'envoi
final hors autorisation, limite quotidienne, « envoyée » seulement avec une confirmation lue sur la page.
"""
from __future__ import annotations

import copy
import json
import re
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import AppStatus, Application, User, now
from . import agent, pipeline, sites
from .agent import MAX_ATTEMPT, _need_user, _stop, sent_today
from .brain import COMPUTER_MEMBERS, get_brain
from .sites import SiteLevel

MAX_TURNS = 40          # tours de conversation au plus par tentative
KEEP_IMAGES = 3         # captures gardées dans la conversation (coût)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip().lower()


def _intro(user: User, app: Application, level: SiteLevel, allowed: bool) -> str:
    p = user.profile
    data = {"candidat": pipeline.candidate_dict(user), "réponses_mémorisées": (p.answers if p else {}) or {},
            "offre": {"intitulé": app.offer.title, "entreprise": app.offer.company, "lien": app.offer.url},
            "lettre_de_motivation_texte": app.letter_text[:4000],
            "documents": ["cv"] + (["letter"] if app.letter_id else []),
            "niveau_du_site": level.value, "envoi_autorisé": allowed}
    return "Candidature à déposer. Données (seule source de vérité) :\n" + json.dumps(data, ensure_ascii=False)


def _page(payload: dict) -> str:
    boxes = [{k: b[k] for k in ("label", "type", "center", "filled") if k in b} for b in (payload.get("boxes") or [])[:120]]
    return json.dumps({"url": payload.get("url", ""), "titre": payload.get("title", ""),
                       "éléments": boxes, "texte": (payload.get("page_text") or "")[:3000]}, ensure_ascii=False)


def _image(payload: dict) -> dict | None:
    head, _, data = (payload.get("screenshot") or "").partition(",")
    if not data:
        return None
    return {"type": "image", "source": {"type": "base64", "media_type": "image/png" if "png" in head else "image/jpeg", "data": data}}


_THINKING = ("thinking", "redacted_thinking")


def _prune(messages: list[dict]) -> list[dict]:
    """Ne garde que les dernières captures : les plus anciennes deviennent une mention (coût).
    Un bloc de réflexion (thinking) est lié au texte exact qui le précède : dès qu'une capture plus ancienne est
    retirée, les réflexions des messages suivants ne sont plus valides et sont retirées aussi (l'API l'accepte)."""
    holders: list[tuple[int, list]] = []
    for n, m in enumerate(messages):
        if isinstance(m.get("content"), list):
            holders.append((n, m["content"]))
            holders += [(n, b["content"]) for b in m["content"] if b.get("type") == "tool_result" and isinstance(b.get("content"), list)]
    seen, first = 0, None
    for n, h in reversed(holders):
        for i in range(len(h) - 1, -1, -1):
            if h[i].get("type") == "image":
                seen += 1
                if seen > KEEP_IMAGES:
                    h[i] = {"type": "text", "text": "[capture précédente retirée]"}
                    first = n if first is None else min(first, n)
    if first is not None:
        strip_thinking(messages, first)
    return messages


def strip_thinking(messages: list[dict], after: int = -1) -> None:
    for n, m in enumerate(messages):
        if n > after and m.get("role") == "assistant" and isinstance(m.get("content"), list):
            kept = [b for b in m["content"] if b.get("type") not in _THINKING]
            m["content"] = kept or [{"type": "text", "text": "…"}]


def _results_turn(prev: list[dict], results: dict, payload: dict) -> list[dict]:
    """tool_result pour chaque action du tour précédent ; la nouvelle capture va avec le dernier résultat."""
    uses = [b for b in prev if b.get("type") == "tool_use"]
    out, failed = [], False
    for i, u in enumerate(uses):
        r = results.get(u["id"]) or {}
        res: dict = {"type": "tool_result", "tool_use_id": u["id"]}
        if u.get("toolset_name"):
            res["toolset_name"] = u["toolset_name"]
        if failed:
            res["content"] = [{"type": "text", "text": "Not executed: an earlier computer action in this turn failed."}]
            res["is_error"] = True
        elif r.get("error"):
            failed = True
            res["content"] = [{"type": "text", "text": str(r["error"])[:300]}]
            res["is_error"] = True
        elif r.get("image"):
            res["content"] = [_image({"screenshot": r["image"]})]
        else:
            res["content"] = [{"type": "text", "text": str(r.get("text") or "OK")[:300]}]
        if i == len(uses) - 1:
            img = _image(payload)
            res["content"] = [{"type": "text", "text": "Page après tes actions :\n" + _page(payload)}] + ([img] if img else []) + res["content"]
        out.append(res)
    if not uses:     # tour précédent sans action : on redonne simplement la page
        img = _image(payload)
        out = [{"type": "text", "text": "Page actuelle :\n" + _page(payload)}] + ([img] if img else [])
    return out


def step(db: Session, user: User, app: Application, payload: dict) -> dict:
    clicked = any(r.get("submit_click") for r in payload.get("results") or [])
    if not clicked and (p := agent.paused_stop(db, user, app)):
        return p
    if app.status != AppStatus.applying:
        return _stop(app, app.status.value, "Cette candidature n'est plus en cours.")
    url = payload.get("url") or app.offer.url
    level = sites.level_for(db, user.id, url)
    if level == SiteLevel.forbidden:
        pipeline.transition(db, app, AppStatus.skipped, f"Site interdit : {sites.domain_of(url)}")
        return _stop(app, "skipped", "Site interdit par tes réglages.")
    started = app.proof.get("attempt_started")
    if started and now() > datetime.fromisoformat(started) + MAX_ATTEMPT:
        app.error = "La candidature a pris plus de 20 minutes sans aboutir : arrêtée pour ne pas tourner en rond."
        pipeline.transition(db, app, AppStatus.failed, app.error)
        return _stop(app, "failed", app.error, keep_tab=True)
    if (payload.get("signals") or {}).get("captcha"):
        return _need_user(db, user, app, "captcha", "Vérification anti-robot affichée", url)

    allowed = level == SiteLevel.auto and sent_today(db, user.id) < user.daily_limit
    session = copy.deepcopy(app.agent_session or {}) or {"messages": [], "turns": 0}
    msgs = session["messages"]
    results = {r.get("id"): r for r in payload.get("results") or [] if r.get("id")}
    if any(r.get("submit_click") for r in results.values()):
        pipeline.journal(db, user.id, "submit_click", "Envoi final", app.id, url=url[:300])
    if any(r.get("blocked") == "submit" for r in results.values()):
        return _prefilled(db, user, app, url)

    if not msgs:
        img = _image(payload)
        msgs.append({"role": "user", "content": [{"type": "text", "text": _intro(user, app, level, allowed)},
                                                  {"type": "text", "text": "Page actuelle :\n" + _page(payload)}] + ([img] if img else [])})
    else:
        msgs.append({"role": "user", "content": _results_turn(msgs[-1]["content"], results, payload)})
    session["turns"] = int(session.get("turns", 0)) + 1
    app.agent_steps += 1
    if session["turns"] > MAX_TURNS:
        app.error = f"Plus de {MAX_TURNS} étapes sans aboutir : arrêtée."
        pipeline.transition(db, app, AppStatus.failed, app.error)
        app.agent_session = None
        return _stop(app, "failed", app.error, keep_tab=True)

    blocks = get_brain().screen_turn(_prune(msgs), {**payload, "candidate": pipeline.candidate_dict(user), "submit_allowed": allowed})
    msgs.append({"role": "assistant", "content": blocks})
    app.agent_session = session
    thought = " ".join(b.get("text", "") for b in blocks if b.get("type") == "text").strip()
    uses = [b for b in blocks if b.get("type") == "tool_use"]
    pipeline.journal(db, user.id, "agent_step", thought[:400] or ", ".join(u["name"] for u in uses), app.id,
                     state="screen", next="continue", url=url[:300], vision=True)

    report = next((u for u in uses if u["name"] == "report"), None)
    if report:
        return _report(db, user, app, report["input"] or {}, payload, url, uses)
    if not uses:
        return _need_user(db, user, app, "question", thought or "L'agent attend une précision.", url)
    actions = []
    for u in uses:
        if u["name"] in COMPUTER_MEMBERS:
            actions.append({"id": u["id"], "name": u["name"], "input": u.get("input") or {}})
        elif u["name"] == "upload_document":
            inp = u.get("input") or {}
            actions.append({"id": u["id"], "name": "upload", "input": {"document": inp.get("document", "cv"),
                                                                       "coordinate": inp.get("coordinate")}})
    return {"actions": actions, "stop": False, "status": "applying", "allow_submit": allowed,
            "message": thought[:200] or "Je continue."}


def _prefilled(db: Session, user: User, app: Application, url: str) -> dict:
    app.proof = {**app.proof, "resume_url": url}
    app.agent_session = None
    pipeline.transition(db, app, AppStatus.prefilled, f"Pré-remplie : {sites.domain_of(url)} n'autorise pas l'envoi automatique")
    pipeline.notify.send(db, user, "prefilled", f"À toi de cliquer : {app.offer.company}",
                         f"Le formulaire {app.offer.title} est rempli. Vérifie et clique « Envoyer » dans l'onglet ouvert.",
                         f"{get_settings().public_url}/#/candidatures/{app.id}", app.id,
                         company=app.offer.company, title=app.offer.title)
    return {"actions": [], "stop": True, "status": "prefilled", "keep_tab": True,
            "message": "Formulaire rempli : vérifie puis clique « Envoyer ». CandiPilot détectera la confirmation."}


def _report(db: Session, user: User, app: Application, r: dict, payload: dict, url: str, uses: list[dict]) -> dict:
    status, msg = r.get("status"), (r.get("message") or "").strip()
    # Les actions sûres du même tour (ex. e-mail tapé avant « connexion requise ») sont exécutées.
    pre = [{"id": u["id"], "name": u["name"], "input": u.get("input") or {}} for u in uses
           if u["name"] in COMPUTER_MEMBERS and u["name"] != "screenshot"]
    if status == "submitted":
        text = (r.get("confirmation_text") or "").strip()
        app.agent_session = None
        app.proof = {**app.proof, "url": url, "confirmation_text": text[:1000], "at": now().isoformat()}
        if text and _norm(text)[:60] in _norm(payload.get("page_text") or ""):
            pipeline.transition(db, app, AppStatus.submitted, "Envoyée (confirmation lue sur la page)")
            pipeline.notify.send(db, user, "submitted", f"Candidature envoyée : {app.offer.company}",
                                 f"{app.offer.title} chez {app.offer.company}. Preuve : « {text[:160]} »",
                                 f"{get_settings().public_url}/#/candidatures/{app.id}", app.id,
                                 company=app.offer.company, title=app.offer.title)
            pipeline.after_submitted(db, user, app)
            return {**_stop(app, "submitted", "Envoyée."), "capture_proof": True}
        pipeline.transition(db, app, AppStatus.uncertain, "Fin sans confirmation vérifiable sur la page : à vérifier, pas de nouvel envoi")
        return _stop(app, "uncertain", "Envoi probable, sans preuve claire : vérifie l'onglet.", keep_tab=True)
    if status == "ready_to_submit":
        return _prefilled(db, user, app, url)
    if status == "expired":
        app.agent_session = None
        pipeline.transition(db, app, AppStatus.skipped, "Offre expirée ou pourvue")
        return _stop(app, "skipped", "Offre expirée.")
    if status == "need_user":
        need = r.get("need") or "question"
        app.agent_session = None
        if need == "login":
            return {**_need_user(db, user, app, "login", f"Connexion requise sur {sites.domain_of(url)}", url),
                    "actions": pre, "watch_login": True}
        if need == "captcha":
            return _need_user(db, user, app, "captcha", msg or "Vérification anti-robot", url)
        if need == "other":
            return _need_user(db, user, app, "blocked", msg or r.get("question") or "Blocage sur la page", url)
        return _need_user(db, user, app, "question", r.get("question") or msg or "Information manquante", url)
    app.agent_session = None
    app.error = msg or "L'agent n'a pas trouvé comment postuler."
    pipeline.transition(db, app, AppStatus.failed, app.error)
    return _stop(app, "failed", app.error, keep_tab=True)
