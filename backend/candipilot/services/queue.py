"""File de tâches en base, idempotente (dedupe_key), réclamée avec FOR UPDATE SKIP LOCKED sous PostgreSQL."""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import case, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import db as dbmod
from ..models import Task, now

MAX_ATTEMPTS = 3


def enqueue(db: Session, kind: str, payload: dict | None = None, user_id: int | None = None,
            dedupe_key: str | None = None, delay_s: float = 0) -> Task | None:
    """Ajoute une tâche. Avec dedupe_key, une tâche déjà en file ou en cours n'est pas dupliquée."""
    if dedupe_key:
        existing = db.scalar(select(Task).where(Task.dedupe_key == dedupe_key))
        if existing:
            if existing.status in ("queued", "running"):
                return existing
            existing.dedupe_key = None   # l'ancienne tâche terminée libère la clé
            db.flush()
    t = Task(kind=kind, payload=payload or {}, user_id=user_id, dedupe_key=dedupe_key,
             run_after=now() + timedelta(seconds=delay_s))
    db.add(t)
    try:
        with db.begin_nested():
            db.flush()
    except IntegrityError:
        return db.scalar(select(Task).where(Task.dedupe_key == dedupe_key))
    return t


URGENT_KINDS = ("prepare", "notify", "watch")


def claim(db: Session) -> Task | None:
    # Ce qui fait avancer une candidature passe avant le tri des offres (qui peut compter des milliers de tâches).
    urgent = case((Task.kind.in_(URGENT_KINDS), 0), else_=1)
    q = (select(Task).where(Task.status == "queued", Task.run_after <= now())
         .order_by(urgent, Task.run_after, Task.id).limit(1))
    if dbmod.is_postgres():
        q = q.with_for_update(skip_locked=True)
    t = db.scalar(q)
    if not t:
        return None
    t.status, t.attempts = "running", t.attempts + 1
    t.run_after = now()          # heure de prise en charge (sert à détecter les tâches abandonnées)
    db.commit()
    return t


def finish(db: Session, t: Task, error: str = "") -> None:
    if error and t.attempts < MAX_ATTEMPTS:
        t.status, t.error = "queued", error[:2000]
        t.run_after = now() + timedelta(seconds=30 * 2 ** t.attempts)   # nouvel essai avec délai croissant
    else:
        t.status, t.error = ("failed" if error else "done"), error[:2000]
        t.finished_at = now()
        t.dedupe_key = None if error else t.dedupe_key
    db.commit()


def release_stuck(db: Session, older_than_s: int = 900) -> int:
    """Remet en file les tâches « running » abandonnées (worker arrêté en plein travail)."""
    limit: datetime = now() - timedelta(seconds=older_than_s)
    stuck = db.scalars(select(Task).where(Task.status == "running", Task.run_after < limit)).all()
    for t in stuck:
        t.status = "queued"
    db.commit()
    return len(stuck)
