"""Offres, candidatures, tableau de bord."""
from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import AppStatus, Application, Event, Offer, Task, User, now
from ..security import current_user
from ..services import agent, discovery, pipeline, queue, usage
from ..services.pipeline import TransitionError

router = APIRouter(prefix="/api", tags=["candidatures"])


def _offer(o: Offer) -> dict:
    return {"id": o.id, "title": o.title, "company": o.company, "location": o.location, "contract": o.contract,
            "url": o.url, "source": o.source, "score": o.score, "score_reasons": o.score_reasons,
            "published_at": o.published_at, "created_at": o.created_at.isoformat()}


def _app(a: Application) -> dict:
    return {"id": a.id, "status": a.status.value, "offer": _offer(a.offer), "site_level": a.site_level,
            "needs_user_reason": "blocked" if a.needs_user_reason == "question" and agent.technical(a.needs_user_detail) else a.needs_user_reason,
            "needs_user_detail": a.needs_user_detail,
            "tailored_cv_id": a.tailored_cv_id, "letter_id": a.letter_id, "cv_warnings": a.cv_warnings,
            "proof": {k: v for k, v in (a.proof or {}).items() if k != "resume_url"}, "error": a.error,
            "submitted_at": a.submitted_at.isoformat() if a.submitted_at else None, "updated_at": a.updated_at.isoformat()}


@router.post("/discover")
def discover(db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    t = queue.enqueue(db, "discover", {}, user.id, dedupe_key=f"discover:{user.id}")
    return {"task_id": t.id if t else None}


KEEP = (AppStatus.submitted, AppStatus.uncertain)   # déjà envoyées, ou peut-être : on les garde (pas de doublon)


class LaunchIn(BaseModel):
    ids: list[int] | None = None


@router.post("/launch")
def launch(body: LaunchIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    """Le signal de départ : les candidatures prêtes partent, dans la limite quotidienne."""
    return {"launched": pipeline.launch(db, user, body.ids)}


class ApplyIn(BaseModel):
    offer_ids: list[int]


@router.post("/offers/apply")
def apply_offers(body: ApplyIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    """Sélection multiple : postuler aux offres choisies."""
    if len(body.offer_ids) > 200:
        raise HTTPException(422, "Sélectionne 200 offres au plus à la fois.")
    return pipeline.apply_to_offers(db, user, body.offer_ids)


@router.post("/reset")
def reset(db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    """Repartir de zéro : efface les offres et les candidatures non envoyées, puis relance la recherche.
    Profil, CV, réponses mémorisées, règles des sites et candidatures envoyées (ou à vérifier) sont conservés."""
    from ..models import Document
    apps = db.scalars(select(Application).where(Application.user_id == user.id, Application.status.not_in(KEEP))).all()
    kept_offers = set(db.scalars(select(Application.offer_id).where(Application.user_id == user.id, Application.status.in_(KEEP))))
    docs = {d for a in apps for d in (a.tailored_cv_id, a.letter_id, (a.proof or {}).get("screenshot_id")) if d}
    ids = [a.id for a in apps]
    if ids:
        db.query(Event).filter(Event.application_id.in_(ids)).delete(synchronize_session=False)
        db.query(Application).filter(Application.id.in_(ids)).delete(synchronize_session=False)
    if docs:
        db.query(Document).filter(Document.id.in_(docs), Document.user_id == user.id,
                                  Document.kind.in_(("tailored_cv", "letter", "proof"))).delete(synchronize_session=False)
    q = db.query(Offer).filter(Offer.user_id == user.id)
    if kept_offers:
        q = q.filter(Offer.id.not_in(kept_offers))
    n_offers = q.delete(synchronize_session=False)
    db.query(Task).filter(Task.user_id == user.id, Task.status == "queued",
                          Task.kind.in_(("discover", "match", "prepare"))).delete(synchronize_session=False)
    db.flush()
    pipeline.journal(db, user.id, "reset", f"Remise à zéro : {n_offers} offres et {len(ids)} candidatures effacées")
    t = queue.enqueue(db, "discover", {}, user.id, dedupe_key=f"discover:{user.id}")
    return {"offers": n_offers, "applications": len(ids), "kept": len(kept_offers), "task_id": t.id if t else None}


@router.get("/offers/page")
def offers_page(group: str = "good", q: str = "", sort: str = "score", offset: int = 0, limit: int = 30,
                db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    """Offres par pages, filtrées et comptées côté serveur (des milliers d'offres possibles).
    Retenue = au niveau d'exigence ou déjà devenue candidature ; en analyse = pas encore notée ; écartée = sous le seuil."""
    from sqlalchemy import and_, exists, or_
    limit = max(1, min(limit, 100))
    min_score = user.preferences.min_score if user.preferences else 70
    has_app = exists().where(Application.offer_id == Offer.id)
    conds = {"good": or_(Offer.score >= min_score, has_app),
             "pending": and_(Offer.score.is_(None), ~has_app),
             "out": and_(Offer.score < min_score, ~has_app)}
    base = select(Offer).where(Offer.user_id == user.id)
    if q.strip():
        like = f"%{q.strip().lower()}%"
        base = base.where(or_(func.lower(Offer.company).like(like), func.lower(Offer.title).like(like), func.lower(Offer.location).like(like)))
    count = lambda c: db.scalar(select(func.count()).select_from(base.where(c).subquery() if c is not None else base.subquery())) or 0  # noqa: E731
    counts = {g: count(c) for g, c in conds.items()}
    counts["all"] = count(None)
    stmt = base.where(conds[group]) if group in conds else base
    order = (Offer.created_at.desc(), Offer.id.desc()) if sort == "recent" else (Offer.score.desc().nulls_last(), Offer.id.desc())
    rows = db.scalars(stmt.order_by(*order).offset(max(0, offset)).limit(limit)).all()
    total = counts.get(group if group in conds else "all", 0)
    # Repères de l'ascenseur : où commence chaque niveau de pertinence (ou chaque période), dans l'ordre affiché.
    if sort == "recent":
        t = now()
        bands = [("Aujourd'hui", Offer.created_at >= t - timedelta(days=1)),
                 ("Cette semaine", and_(Offer.created_at < t - timedelta(days=1), Offer.created_at >= t - timedelta(days=7))),
                 ("Ce mois-ci", and_(Offer.created_at < t - timedelta(days=7), Offer.created_at >= t - timedelta(days=30))),
                 ("Plus ancien", Offer.created_at < t - timedelta(days=30))]
    else:
        bands = [("Très pertinente", Offer.score >= 85), ("Pertinente", and_(Offer.score >= 70, Offer.score < 85)),
                 ("Possible", and_(Offer.score >= 50, Offer.score < 70)), ("Peu pertinente", Offer.score < 50),
                 ("En analyse", Offer.score.is_(None))]
    marks, at = [], 0
    for label, c in bands:
        n = db.scalar(select(func.count()).select_from(stmt.where(c).subquery())) or 0
        if n:
            marks.append({"label": label, "offset": at, "count": n})
        at += n
    return {"items": [_offer(o) for o in rows], "total": total, "counts": counts, "offset": offset, "limit": limit, "marks": marks}


@router.post("/offers/reanalyse")
def reanalyse(db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    """Refait l'analyse des offres déjà notées par Claude (changement de modèle ou de critères de notation).
    Les offres devenues des candidatures ne sont pas touchées, les offres écartées sans IA non plus."""
    taken = {a.offer_id for a in db.scalars(select(Application).where(Application.user_id == user.id))}
    n = 0
    for o in db.scalars(select(Offer).where(Offer.user_id == user.id, Offer.score.is_not(None), Offer.score > 0)):
        if o.id in taken:
            continue
        o.score, o.score_reasons = None, {}
        queue.enqueue(db, "match", {"offer_id": o.id}, user.id, dedupe_key=f"rematch:{o.id}:{now().timestamp():.0f}")
        n += 1
    pipeline.journal(db, user.id, "status", f"Nouvelle analyse demandée pour {n} offre(s)")
    return {"queued": n}


@router.get("/offers")
def offers(min_score: int = 0, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    rows = db.scalars(select(Offer).where(Offer.user_id == user.id, func.coalesce(Offer.score, 0) >= min_score)
                      .order_by(Offer.score.desc().nulls_last(), Offer.id.desc()).limit(300)).all()
    return [_offer(o) for o in rows]


class OfferIn(BaseModel):
    url: str
    title: str
    company: str = ""
    location: str = ""
    description: str = ""


@router.post("/offers", status_code=201)
def add_offer(body: OfferIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    """Offre ajoutée à la main (lien trouvé ailleurs) : elle passe dans le même circuit."""
    if not body.url.startswith(("http://", "https://")):
        raise HTTPException(422, "Lien invalide.")
    p = discovery.JobPosting("manual", body.url, body.title, body.company, body.location, description=body.description)
    fp = discovery.fingerprint(p)
    if db.scalar(select(Offer).where(Offer.user_id == user.id, Offer.fingerprint == fp)):
        raise HTTPException(409, "Offre déjà connue.")
    o = Offer(user_id=user.id, source="manual", url=body.url, title=body.title, company=body.company,
              location=body.location, description=body.description, fingerprint=fp)
    db.add(o)
    db.flush()
    queue.enqueue(db, "match", {"offer_id": o.id}, user.id, dedupe_key=f"match:{o.id}")
    return _offer(o)


@router.delete("/offers/{offer_id}")
def delete_offer(offer_id: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    """Retire une offre (et sa candidature non envoyée). Elle ne revient pas aux recherches suivantes."""
    from ..models import Document
    o = db.get(Offer, offer_id)
    if not o or o.user_id != user.id:
        raise HTTPException(404, "Offre introuvable.")
    a = db.scalar(select(Application).where(Application.offer_id == o.id))
    if a and a.status in KEEP:
        raise HTTPException(409, "Cette candidature est déjà partie : elle reste dans ton historique.")
    if a and a.status == AppStatus.applying:
        raise HTTPException(409, "Candidature en cours d'envoi : attends qu'elle se termine, puis retire l'offre.")
    if a:
        docs = [d for d in (a.tailored_cv_id, a.letter_id, (a.proof or {}).get("screenshot_id")) if d]
        db.query(Event).filter(Event.application_id == a.id).delete(synchronize_session=False)
        db.delete(a)
        db.flush()
        if docs:
            db.query(Document).filter(Document.id.in_(docs), Document.user_id == user.id,
                                      Document.kind.in_(("tailored_cv", "letter", "proof"))).delete(synchronize_session=False)
    pipeline.journal(db, user.id, "offer_removed", f"Offre retirée : {o.title} ({o.company})", fp=o.fingerprint, url=o.url[:500])
    db.delete(o)
    return {"ok": True}


@router.get("/applications")
def applications(status: str = "", db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    q = select(Application).where(Application.user_id == user.id)
    if status:
        q = q.where(Application.status == AppStatus(status))
    return [_app(a) for a in db.scalars(q.order_by(Application.updated_at.desc()).limit(500))]


def _own(db: Session, user: User, app_id: int) -> Application:
    a = db.get(Application, app_id)
    if not a or a.user_id != user.id:
        raise HTTPException(404, "Candidature introuvable.")
    return a


@router.get("/applications/{app_id}")
def application(app_id: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    a = _own(db, user, app_id)
    events = db.scalars(select(Event).where(Event.application_id == a.id).order_by(Event.id)).all()
    out = _app(a) | {"letter_text": a.letter_text, "events": [
        {"kind": e.kind, "message": e.message, "data": e.data, "at": e.created_at.isoformat()} for e in events]}
    if pipeline.is_admin(user):          # coût réel de Claude : visible de l'exploitant seulement
        out["cost"] = usage.for_application(db, a)
    return out


@router.get("/ops/accounts")
def ops_accounts(db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    """Diagnostic exploitant : où en est chaque compte (compteurs seulement, pas le contenu des offres)."""
    from collections import Counter

    from ..models import User as U
    if not pipeline.is_admin(user):
        raise HTTPException(403, "Réservé à l'exploitant.")
    out = []
    for u in db.scalars(select(U).order_by(U.id)):
        offers = db.execute(select(Offer.score, Offer.source, Offer.description, Offer.score_reasons)
                            .where(Offer.user_id == u.id)).all()
        pending_read = sum(1 for sc, src, d, _ in offers if sc is None and src in pipeline.BROWSER_READ_SOURCES and not d)
        reasons = Counter()
        for sc, _, _, sr in offers:
            if sc == 0:
                r = (sr or {}).get("dealbreaker") or ((sr or {}).get("gaps") or [""])[0] or "?"
                reasons[r.split(":")[0].strip()[:60]] += 1
        apps = Counter(a.status.value for a in db.scalars(select(Application).where(Application.user_id == u.id)))
        tq = db.execute(select(Task.kind, Task.status, func.count(Task.id)).where(Task.user_id == u.id,
                        Task.status.in_(("queued", "running"))).group_by(Task.kind, Task.status)).all()
        last = db.scalar(select(Event).where(Event.user_id == u.id, Event.kind == "discover")
                         .order_by(Event.id.desc()).limit(1))
        issue = db.scalar(select(Event).where(Event.user_id == u.id, Event.kind == "brain_issue")
                          .order_by(Event.id.desc()).limit(1))
        out.append({
            "user": u.id, "email": u.email, "own_key": bool(u.anthropic_key_enc), "paused": u.paused,
            "extension_version": u.extension_version,
            "offers": {"total": len(offers), "analysees_retenues": sum(1 for sc, *_ in offers if (sc or 0) > 0),
                       "ecartees_sans_ia": sum(1 for sc, *_ in offers if sc == 0),
                       "en_attente_lecture_extension": pending_read,
                       "en_attente_analyse": sum(1 for sc, *_ in offers if sc is None) - pending_read},
            "motifs_ecartees": dict(reasons.most_common(6)),
            "applications": dict(apps),
            "taches": [{"kind": k, "status": st, "n": int(n)} for k, st, n in tq],
            "derniere_recherche": {"at": last.created_at.isoformat(), "found": (last.data or {}).get("found"),
                                   "new": (last.data or {}).get("new")} if last else None,
            "dernier_blocage": {"at": issue.created_at.isoformat(), "cause": (issue.data or {}).get("cause")} if issue else None,
        })
    return out


@router.get("/usage")
def usage_summary(days: int = 30, everyone: int = 0, db: Session = Depends(get_db, scope="function"),
                  user: User = Depends(current_user)):
    """Consommation de Claude sur la période (exploitant) : la sienne, ou celle de tous les comptes."""
    if not pipeline.is_admin(user):
        raise HTTPException(403, "Réservé à l'exploitant.")
    return usage.summary(db, None if everyone else user.id, max(1, min(days, 365)))


class ResumeIn(BaseModel):
    answer: str = ""


def _act(fn):
    try:
        fn()
    except TransitionError as e:
        raise HTTPException(409, str(e))


@router.post("/applications/{app_id}/validate")
def validate(app_id: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    a = _own(db, user, app_id)
    _act(lambda: pipeline.validate(db, user, a))
    return _app(a)


@router.post("/applications/{app_id}/skip")
def skip(app_id: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    a = _own(db, user, app_id)
    _act(lambda: pipeline.transition(db, a, AppStatus.skipped, "Ignorée par l'utilisateur"))
    return _app(a)


@router.post("/applications/{app_id}/resume")
def resume(app_id: int, body: ResumeIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    a = _own(db, user, app_id)
    _act(lambda: agent.resume(db, user, a, body.answer))
    return _app(a)


@router.post("/applications/{app_id}/confirm-sent")
def confirm_sent(app_id: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    a = _own(db, user, app_id)
    _act(lambda: agent.user_confirmed_sent(db, user, a))
    return _app(a)


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    counts = dict(db.execute(select(Application.status, func.count()).where(Application.user_id == user.id)
                             .group_by(Application.status)).all())
    return {"offers": db.scalar(select(func.count(Offer.id)).where(Offer.user_id == user.id)) or 0,
            "applications": {s.value: counts.get(s, 0) for s in AppStatus},
            "sent_last_24h": agent.sent_today(db, user.id), "daily_limit": user.daily_limit, "paused": user.paused,
            "to_do": [_app(a) for a in agent.open_for_user(db, user)],
            "brain_issue": pipeline.brain_issue(db, user.id, pipeline.is_admin(user)),
            "notifications_unread": unread_count(db, user),
            "unscored": db.scalar(select(func.count(Offer.id)).where(Offer.user_id == user.id, Offer.score.is_(None))) or 0,
            "relevant": db.scalar(select(func.count(Offer.id)).where(
                Offer.user_id == user.id, Offer.score >= (user.preferences.min_score if user.preferences else 70))) or 0,
            "last_search": _last_search(db, user),
            "search_running": bool(db.scalar(select(Task.id).where(Task.user_id == user.id, Task.kind == "discover",
                                                                   Task.status.in_(("queued", "running"))).limit(1)))}


# ---------------------------------------------------------------- cloche : notifications de l'utilisateur
# Le repère « lu » est un événement notify_read (data.upto = dernier id vu) : aucune colonne à ajouter.
SHOWN = ("needs_user", "submitted", "prefilled", "failed", "ops_alert")


def _seen_upto(db: Session, user: User) -> int:
    e = db.scalar(select(Event).where(Event.user_id == user.id, Event.kind == "notify_read").order_by(Event.id.desc()).limit(1))
    return int((e.data or {}).get("upto", 0)) if e else 0


def _notif_query(user: User):
    return select(Event).where(Event.user_id == user.id, Event.kind == "notify")


def unread_count(db: Session, user: User) -> int:
    upto = _seen_upto(db, user)
    rows = db.scalars(_notif_query(user).where(Event.id > upto).order_by(Event.id.desc()).limit(100)).all()
    return sum(1 for e in rows if (e.data or {}).get("event") in SHOWN)


@router.get("/notifications")
def notifications(limit: int = 20, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    upto, items = _seen_upto(db, user), []
    for e in db.scalars(_notif_query(user).order_by(Event.id.desc()).limit(200)).all():
        d = e.data or {}
        if d.get("event") not in SHOWN:
            continue
        pl = d.get("payload") or {}
        link = d.get("link") or pl.get("link") or ""
        a = db.get(Application, e.application_id) if e.application_id else None
        items.append({"id": e.id, "event": d["event"], "subject": e.message,
                      "text": d.get("text") or pl.get("message") or "",
                      "link": ("#" + link.split("#", 1)[1]) if "#" in link else (f"#/candidatures/{a.id}" if a else ""),
                      "company": a.offer.company if a else pl.get("company", ""),
                      "title": a.offer.title if a else pl.get("title", ""),
                      "reason": d.get("reason") or pl.get("reason") or "",
                      "at": e.created_at.isoformat(), "unread": e.id > upto})
        if len(items) >= max(1, min(limit, 50)):
            break
    return {"items": items, "unread": sum(1 for i in items if i["unread"])}


class ReadIn(BaseModel):
    upto: int


@router.post("/notifications/read")
def notifications_read(body: ReadIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    mark = db.scalar(select(Event).where(Event.user_id == user.id, Event.kind == "notify_read").order_by(Event.id.desc()).limit(1))
    top = db.scalar(select(func.max(Event.id)).where(Event.user_id == user.id, Event.kind == "notify")) or 0
    upto = max(min(body.upto, top), _seen_upto(db, user))
    if mark:
        mark.data = {"upto": upto}
    else:
        db.add(Event(user_id=user.id, kind="notify_read", message="Notifications lues", data={"upto": upto}))
    db.flush()
    return {"unread": unread_count(db, user)}


def _last_search(db: Session, user: User) -> dict | None:
    """Dernière recherche : quand, combien, et l'état de chaque source (configurée, en panne, absente)."""
    e = db.scalar(select(Event).where(Event.user_id == user.id, Event.kind == "discover").order_by(Event.id.desc()).limit(1))
    if not e:
        return None
    d = e.data or {}
    return {"at": e.created_at.isoformat(), "found": d.get("found", 0), "new": d.get("new", 0), "sources": d.get("sources") or []}
