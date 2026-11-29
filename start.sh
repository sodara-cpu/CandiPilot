#!/bin/sh
# Démarrage : migrations, worker (processus séparé, relancé s'il s'arrête), puis le site.
set -e
cd backend
alembic upgrade head
(
  while true; do
    python -m candipilot.worker || echo "worker arrêté (code $?), relance dans 5 s"
    sleep 5
  done
) &
exec uvicorn candipilot.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips='*'
