#!/bin/sh
set -eu
: "${SECRET_KEY:?Configura SECRET_KEY}"
: "${DATABASE_URL:?Configura DATABASE_URL de pruebas}"
flask --app app bootstrap
if [ "${RUN_DEMO_SEED:-no}" = yes ]; then flask --app app seed-demo-full; fi
exec gunicorn app:app --bind "0.0.0.0:${PORT:-10000}" --workers 1 --threads 4 --timeout 90
