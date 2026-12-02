#!/bin/sh
set -e

mkdir -p "$MTGATHER_DATA" "$MTGATHER_ARCHIVE"

python manage.py migrate --noinput
python manage.py collectstatic --noinput --clear >/dev/null

python manage.py watch_log &

exec gunicorn config.wsgi:application \
  --bind 0.0.0.0:8010 \
  --workers 2 \
  --timeout 120 \
  --access-logfile - \
  --error-logfile -
