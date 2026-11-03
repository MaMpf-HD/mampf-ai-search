#!/usr/bin/env bash
set -Eeuo pipefail

umask 027
cd /opt/mampfsearch

case "${1:-api}" in
  api)
    exec uvicorn app.main:app \
      --host 0.0.0.0 \
      --port "${MAMPFSEARCH_PORT:-8000}" \
      --workers "${MAMPFSEARCH_API_WORKERS:-1}"
    ;;
  worker)
    exec python -m app.services.ingest_worker
    ;;
  migrate)
    exec alembic upgrade head
    ;;
  *)
    exec "$@"
    ;;
esac
