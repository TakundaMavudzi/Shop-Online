#!/bin/sh
set -eu

MEDIA_STORAGE_DIR="${RAILWAY_VOLUME_MOUNT_PATH:-${MEDIA_ROOT:-/data}}"
export MEDIA_ROOT="$MEDIA_STORAGE_DIR"
mkdir -p "$MEDIA_STORAGE_DIR"
cp -rn media/. "$MEDIA_STORAGE_DIR"/

python manage.py migrate
python manage.py collectstatic --noinput
exec gunicorn ecom.wsgi:application --bind "0.0.0.0:${PORT:-8080}"
