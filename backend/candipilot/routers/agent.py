"""API des « mains » (extension) et des webhooks n8n."""
from __future__ import annotations

import base64

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import AppStatus, Application, Document, Event, Offer, User, now
from ..security import extension_user, hooks_auth
from ..services import agent, queue

router = APIRouter(prefix="/api/agent", tags=["agent"])
hooks = APIRouter(prefix="/api/hooks", tags=["n8n"], dependencies=[Depends(hooks_auth)])


def _own(db: Session, user: User, app_id: int) -> Application:
    a = db.get(Application, app_id)
    if not a or a.user_id != user.id:
        raise HTTPException(404, "Candidature introuvable.")
    return a


@router.get("/next")
def next_job(reads: int = 0, v: str = "", db: Session = Depends(get_db, scope="function"), user: User = Depends(extension_user)):
    """`reads=1` : l'extension sait lire des fiches (2.1+). Les versions plus anciennes ne reçoivent que des candidatures.
    Chaque appel vaut signe de vie : l'interface affiche si l'extension est connectée."""
    user.extension_seen_at, user.extension_version = now(), (v or user.extension_version or "")[:20]
    return {"job": agent.next_job(db, user, reads=bool(reads))}


class ReadIn(BaseModel):
    offer_id: int
    ld: list[str] = []          # contenus des blocs <script type="application/ld+json"> de la fiche


@router.post("/read")
def read(body: ReadIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(extension_user)):
    o = db.get(Offer, body.offer_id)
    if not o or o.user_id != user.id:
        raise HTTPException(404, "Offre introuvable.")
    if o.description or o.score is not None:
        return {"ok": True, "status": "already"}
    return agent.receive_read(db, user, o, [b[:200_000] for b in body.ld])


class StepIn(BaseModel):
    application_id: int
    snapshot: dict


@router.post("/step")
def step(body: StepIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(extension_user)):
    from ..services import pipeline
    from ..services.brain import BrainUnavailable
    a = _own(db, user, body.application_id)
    try:
        return agent.step(db, user, a, body.snapshot)
    except BrainUnavailable as e:        # crédit ou clé : on rend la main sans compter d'échec, reprise automatique
        pipeline.flag_brain_issue(db, user.id, e.cause)
        if a.status == pipeline.AppStatus.applying:
            pipeline.transition(db, a, pipeline.AppStatus.queued, f"{pipeline.SERVICE_PAUSED} : reprise automatique plus tard")
        return {"actions": [], "stop": True, "status": "queued", "message": f"{pipeline.SERVICE_PAUSED} : la candidature reprendra plus tard."}


@router.post("/watch")
def watch(body: StepIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(extension_user)):
    return agent.watch(db, user, _own(db, user, body.application_id), body.snapshot)


class ResumeIn(BaseModel):
    application_id: int
    in_place: bool = False      # l'extension garde l'onglet ouvert et continue elle-même


@router.post("/resume")
def resume(body: ResumeIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(extension_user)):
    a = _own(db, user, body.application_id)
    if body.in_place:
        job = agent.resume_here(db, user, a)
        return {"status": a.status.value, "job": job}
    agent.resume(db, user, a)
    return {"status": a.status.value, "job": None}


class ScreenIn(BaseModel):
    application_id: int
    page: dict


@router.post("/screen")
def screen(body: ScreenIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(extension_user)):
    """Mode écran : capture + éléments positionnés + résultats des actions → prochaines actions souris/clavier."""
    from ..services import pipeline, screen_agent
    from ..services.brain import BrainUnavailable
    a = _own(db, user, body.application_id)
    try:
        return screen_agent.step(db, user, a, body.page)
    except BrainUnavailable as e:
        if e.cause == "model":          # le modèle ne propose pas la vision écran : on continue en mode texte
            a.agent_session = None
            pipeline.journal(db, user.id, "agent_step", "Mode écran indisponible : bascule en mode texte", a.id, state="text")
            return {"actions": [], "stop": False, "switch": "text", "status": "applying", "message": "Bascule en mode texte."}
        pipeline.flag_brain_issue(db, user.id, e.cause)   # crédit ou clé : on rend la main sans compter d'échec
        a.agent_session = None
        pipeline.transition(db, a, pipeline.AppStatus.queued, f"{pipeline.SERVICE_PAUSED} : reprise automatique plus tard")
        return {"actions": [], "stop": True, "status": "queued", "message": f"{pipeline.SERVICE_PAUSED} : la candidature reprendra plus tard."}


class AbortIn(BaseModel):
    application_id: int
    error: str = ""


@router.post("/abort")
def abort(body: AbortIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(extension_user)):
    """L'extension n'a pas pu poursuivre (onglet fermé, page inaccessible…)."""
    a = _own(db, user, body.application_id)
    agent.interrupt(db, user, a, body.error[:120] or "erreur de l'extension")
    return {"status": a.status.value}


class ProofIn(BaseModel):
    application_id: int
    image: str          # data:image/png;base64,…


@router.post("/proof")
def proof(body: ProofIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(extension_user)):
    a = _own(db, user, body.application_id)
    if a.status != AppStatus.submitted:
        raise HTTPException(409, "Pas de capture sans envoi confirmé.")
    head, _, data = body.image.partition(",")
    raw = base64.b64decode(data)[: 5 * 1024 * 1024]
    doc = Document(user_id=user.id, kind="proof", filename=f"preuve_{a.id}.png", mime="image/png" if "png" in head else "image/jpeg", content=raw)
    db.add(doc)
    db.flush()
    a.proof = {**a.proof, "screenshot_id": doc.id}
    return {"document_id": doc.id}


@router.get("/file/{doc_id}")
def file(doc_id: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(extension_user)):
    doc = db.get(Document, doc_id)
    if not doc or doc.user_id != user.id or doc.kind not in ("cv", "tailored_cv", "letter"):
        raise HTTPException(404, "Document introuvable.")
    return Response(doc.content, media_type=doc.mime, headers={"X-Filename": doc.filename})


# ---------------------------------------------------------------- n8n

@hooks.post("/discover-all")
def discover_all(db: Session = Depends(get_db, scope="function")):
    """Appelé par le workflow n8n planifié : lance la découverte pour chaque utilisateur actif."""
    users = db.scalars(select(User).where(User.paused.is_(False))).all()
    for u in users:
        queue.enqueue(db, "discover", {}, u.id, dedupe_key=f"discover:{u.id}")
    return {"queued": len(users)}


@hooks.get("/digest")
def digest(db: Session = Depends(get_db, scope="function")):
    """Résumé par utilisateur pour un e-mail récapitulatif envoyé par n8n."""
    out = []
    for u in db.scalars(select(User)).all():
        apps = db.scalars(select(Application).where(Application.user_id == u.id)).all()
        by = {}
        for a in apps:
            by[a.status.value] = by.get(a.status.value, 0) + 1
        out.append({"email": u.email, "first_name": u.profile.first_name if u.profile else "", "counts": by,
                    "sent_last_24h": agent.sent_today(db, u.id),
                    "to_do": [{"id": a.id, "company": a.offer.company, "title": a.offer.title, "reason": a.needs_user_reason or a.status.value}
                              for a in agent.open_for_user(db, u)]})
    return out


@hooks.get("/notifications")
def pending_notifications(limit: int = 50, db: Session = Depends(get_db, scope="function")):
    """Mode relève : notifications en attente, à envoyer par n8n (une par élément)."""
    rows = db.scalars(select(Event).where(Event.kind == "notify").order_by(Event.id).limit(2000)).all()
    out = [{"id": e.id, **(e.data.get("payload") or {})} for e in rows if (e.data or {}).get("pending")]
    return out[:limit]


class AckIn(BaseModel):
    ids: list[int]


@hooks.post("/notifications/ack")
def ack_notifications(body: AckIn, db: Session = Depends(get_db, scope="function")):
    """n8n confirme l'envoi : les notifications ne seront plus renvoyées."""
    n = 0
    for e in db.scalars(select(Event).where(Event.id.in_(body.ids), Event.kind == "notify")).all():
        if (e.data or {}).get("pending"):
            e.data = {**e.data, "pending": False, "delivered_by": "n8n"}
            n += 1
    return {"acknowledged": n}
