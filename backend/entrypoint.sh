#!/usr/bin/env sh
set -e

# Wait for the database, run migrations, then start the API. Used by the backend
# container in docker-compose. Migrations create the schema + TimescaleDB
# hypertable/policies (Fase 0).

echo "[entrypoint] running database migrations..."
alembic upgrade head

echo "[entrypoint] starting API on :8000"
exec uvicorn main:app --host 0.0.0.0 --port 8000
