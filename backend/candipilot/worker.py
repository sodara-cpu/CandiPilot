"""Worker de fond, processus séparé du site : `python -m candipilot.worker`.

Exécute la file (découverte, analyse, préparation) et, si n8n n'est pas branché, planifie lui-même la
découverte périodique de chaque utilisateur. Plusieurs workers peuvent tourner en parallèle sous PostgreSQL.
"""
from __future__ import annotations

import logging
import signal
import time
from datetime import timedelta

from sqlalchemy import select

from .config import get_settings
from .db import SessionLocal
from .models import Application, AppStatus, Event, Offer, Task, User, now
from .services import pipeline, queue
from .services.brain import BrainUnavailable

BRAIN_RETRY_MIN = 10

log = logging.getLogger("candipilot.worker")
_running = True


def handle(db, t: Task) -> None:
    user = db.get(User, t.user_id) if t.user_id else None
    if user is None:
        return
    if t.kind == "discover":
        pipeline.run_discover(db, user)
    elif t.kind == "match":
        offer = db.get(Offer, t.payload["offer_id"])
        if offer and offer.score is None:
            pipeline.run_match(db, user, offer)
    elif t.kind == "prepare":
        app = db.get(Application, t.payload["application_id"])
        if app:
            pipeline.run_prepare(db, user, app)
    elif t.kind == "tracker":
        from .services import tracker
        app = db.get(Application, t.payload["application_id"])
        if app and user.tracker_url:
            tracker.run(db, user, app)
    else:
        raise ValueError(f"Tâche inconnue : {t.kind}")


def run_once(db) -> bool:
    """Exécute une tâche si disponible. Renvoie False si la file est vide."""
    t = queue.claim(db)
    if not t:
        return False
    try:
        handle(db, t)
        db.commit()
        queue.finish(db, t)
    except BrainUnavailable as e:
        # Claude refuse tout (crédit, clé) : la tâche attend, sans consommer ses essais, et l'utilisateur est informé.
        db.rollback()
        log.warning("Claude indisponible (%s) : tâche %s %s reportée", e.cause, t.id, t.kind)
        t = db.get(Task, t.id)
        t.status, t.attempts, t.error = "queued", max(0, t.attempts - 1), str(e)
        t.run_after = now() + timedelta(minutes=BRAIN_RETRY_MIN)
        if t.user_id:
            pipeline.flag_brain_issue(db, t.user_id, e.cause)
        db.commit()
    except Exception as e:  # noqa: BLE001
        db.rollback()
        log.exception("tâche %s %s", t.id, t.kind)
        t = db.get(Task, t.id)
        queue.finish(db, t, f"{type(e).__name__}: {e}")
    return True


def drain(max_tasks: int = 1000) -> int:
    """Vide la file (utilisé par les tests et en mode démo)."""
    n = 0
    with SessionLocal() as db:
        while n < max_tasks and run_once(db):
            n += 1
    return n


def schedule_discovery(db) -> None:
    every = timedelta(hours=get_settings().discovery_every_hours)
    for u in db.scalars(select(User).where(User.paused.is_(False))).all():
        last = db.scalar(select(Event.created_at).where(Event.user_id == u.id, Event.kind == "discover")
                         .order_by(Event.id.desc()).limit(1))
        if last is None or now() - (last if last.tzinfo else last.replace(tzinfo=now().tzinfo)) > every:
            queue.enqueue(db, "discover", {}, u.id, dedupe_key=f"discover:{u.id}")
    db.commit()


def resume_matched(db) -> int:
    """Candidatures retenues dont la préparation s'est perdue (tâche échouée, redémarrage) : on la relance."""
    n = 0
    for app_id, user_id in db.execute(select(Application.id, Application.user_id)
                                      .where(Application.status == AppStatus.matched)).all():
        t = queue.enqueue(db, "prepare", {"application_id": app_id}, user_id, dedupe_key=f"prepare:{app_id}")
        n += 1 if t is not None and t.status == "queued" and t.attempts == 0 else 0
    db.commit()
    return n


def main() -> None:
    s = get_settings()
    log.info("worker démarré (cerveau %s)", "simulé" if s.use_fake_llm else "Claude")

    def stop(*_):
        global _running
        _running = False
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    with SessionLocal() as db:
        # Au démarrage, une tâche restée « en cours » vient d'un worker arrêté (redéploiement, mémoire) : on la reprend.
        n = queue.release_stuck(db, older_than_s=120)
        if n:
            log.info("%d tâche(s) interrompue(s) remise(s) en file", n)
    last_sched = 0.0
    while _running:
        with SessionLocal() as db:
            if time.time() - last_sched > 600:
                if s.internal_scheduler:
                    schedule_discovery(db)
                queue.release_stuck(db)
                resume_matched(db)
                last_sched = time.time()
            busy = run_once(db)
        if not busy:
            time.sleep(s.worker_poll_seconds)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    main()
