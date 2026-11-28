#!/bin/sh
# Démarrage : migrations, worker (processus séparé), puis le site.
set -e
cd backend
alembic upgrade head
python -m candipilot.worker &
exec uvicorn candipilot.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips='*'
