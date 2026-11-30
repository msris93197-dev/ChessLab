#!/bin/sh
# Production start command (Render free plan): run migrations, then start the API.
# The free plan has no pre-deploy command, and a single instance runs this once per deploy.
# Render's Docker Command field is set to:  sh start.sh
set -e
alembic upgrade head
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
