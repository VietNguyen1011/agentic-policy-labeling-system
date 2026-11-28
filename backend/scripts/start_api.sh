#!/bin/sh
# API container entrypoint: migrate, make sure policy v1 exists, serve.
set -e
cd /app/backend
alembic upgrade head
python -m scripts.bootstrap
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers
