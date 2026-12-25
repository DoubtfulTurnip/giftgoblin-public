#!/bin/sh
set -eu

MAX_ATTEMPTS="${MIGRATION_MAX_ATTEMPTS:-10}"
SLEEP_SECONDS="${MIGRATION_RETRY_DELAY_SECONDS:-3}"

attempt=1
while [ "$attempt" -le "$MAX_ATTEMPTS" ]; do
  if alembic upgrade head; then
    python scripts/bootstrap.py
    exec uvicorn app.main:app --host 0.0.0.0 --port 8000
  fi

  echo "Migration attempt $attempt/$MAX_ATTEMPTS failed; retrying in ${SLEEP_SECONDS}s..."
  attempt=$((attempt + 1))
  sleep "$SLEEP_SECONDS"
done

echo "Database migrations failed after $MAX_ATTEMPTS attempts."
exit 1
