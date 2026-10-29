#!/usr/bin/env bash
# Start command for Render. LF line endings required.
set -u
if [ -n "${ADMIN_PASSWORD:-}" ]; then
  # creates the first admin; skips (with a warning) if the user already exists
  python manage.py create_admin --username "${ADMIN_USERNAME:-admin}" --password "$ADMIN_PASSWORD" || true
fi
exec gunicorn config.wsgi:application --workers 1 --threads 4 --timeout 120 --bind "0.0.0.0:${PORT:-10000}"
