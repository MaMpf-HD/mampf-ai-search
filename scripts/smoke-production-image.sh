#!/usr/bin/env bash
set -Eeuo pipefail

repository_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
compose_file="${repository_root}/docker/compose.production.yml"
# Keep the project name unique and non-configurable: cleanup removes every
# volume belonging to this isolated Compose project.
project_name="mampfsearch-smoke-$$-${RANDOM}"
image_name="${MAMPFSEARCH_SMOKE_IMAGE:-mampfsearch:smoke}"
host_port="${MAMPFSEARCH_SMOKE_PORT:-18080}"
skip_build="${MAMPFSEARCH_SMOKE_SKIP_BUILD:-false}"

export MAMPFSEARCH_IMAGE="${image_name}"
export MAMPFSEARCH_BIND_ADDRESS=127.0.0.1
export MAMPFSEARCH_HOST_PORT="${host_port}"
export MAMPFSEARCH_PORT=8000
export MAMPFSEARCH_API_WORKERS=1
export MAMPF_API_SECRET=0123456789abcdef0123456789abcdef
export MAMPF_CONTAINER_BASE_URL=https://mampf.example.invalid
export POSTGRES_HOST=db
export POSTGRES_PORT=5432
export POSTGRES_USER=mampf
export POSTGRES_PASSWORD=mampfsearch-smoke-password
export POSTGRES_DB=mampfsearch
export REDIS_HOST=redis
export REDIS_PORT=6379
export TRANSCRIPTION_QUEUE_NAME=transcription
export EMBEDDING_BASE_URL=http://127.0.0.1:9/v1
export EMBEDDING_MODEL_NAME=mampf-embedding-bge-m3
export WHISPER_BASE_URL=http://127.0.0.1:9
export AUDIO_DIR=/var/lib/mampfsearch/audio
export TRANSCRIPT_STORE_DIR=/var/lib/mampfsearch/transcripts
export CACHE_DIR=/var/lib/mampfsearch/cache

compose=(
  docker compose
  --project-name "${project_name}"
  --file "${compose_file}"
)

cleanup() {
  "${compose[@]}" down --volumes --remove-orphans >/dev/null 2>&1 || true
}
trap cleanup EXIT

cd "${repository_root}"

case "${skip_build}" in
  true)
    echo "Using existing image ${image_name}"
    docker image inspect "${image_name}" >/dev/null
    ;;
  false)
    echo "Building ${image_name}"
    docker build \
      --file docker/production/Dockerfile \
      --tag "${image_name}" \
      .
    ;;
  *)
    echo "MAMPFSEARCH_SMOKE_SKIP_BUILD must be true or false" >&2
    exit 2
    ;;
esac

echo "Starting the production stack and applying migrations"
"${compose[@]}" up --detach --wait api worker

echo "Checking database migrations"
test "$(
  "${compose[@]}" exec -T db \
    psql -At -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" \
      -c "SELECT count(*) FROM alembic_version;"
)" = "1"

echo "Checking API health"
python3 - "${host_port}" <<'PY'
import sys
import urllib.request

port = sys.argv[1]
with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=3) as response:
    if response.status != 200 or response.read() != b'{"status":"ok"}':
        raise SystemExit("unexpected API health response")
PY

echo "Checking runtime identity and dependencies"
test "$("${compose[@]}" exec -T api id -u)" = "10001"
"${compose[@]}" exec -T api python - <<'PY'
import importlib.util
import shutil

from app.main import app

assert app.title == "MaMpfsearch API"
assert shutil.which("ffmpeg") is not None
for package in ("pytest", "ruff", "torch", "whisperx"):
    assert importlib.util.find_spec(package) is None, package
PY

echo "Checking worker registration"
"${compose[@]}" exec -T worker python - <<'PY'
import os

from redis import Redis
from rq import Worker

connection = Redis(
    host=os.environ["REDIS_HOST"],
    port=int(os.environ["REDIS_PORT"]),
)
if Worker.count(connection=connection) < 1:
    raise SystemExit("RQ worker is not registered")
PY

echo "Checking shared runtime storage"
"${compose[@]}" exec -T worker python - <<'PY'
from pathlib import Path

path = Path("/var/lib/mampfsearch/transcripts/smoke.txt")
path.write_text("shared-volume", encoding="utf-8")

for directory in ("audio", "cache"):
    probe = Path("/var/lib/mampfsearch") / directory / "smoke.txt"
    probe.write_text("writable", encoding="utf-8")
    probe.unlink()
PY
"${compose[@]}" exec -T api python - <<'PY'
from pathlib import Path

path = Path("/var/lib/mampfsearch/transcripts/smoke.txt")
assert path.read_text(encoding="utf-8") == "shared-volume"
path.unlink()
PY

echo "Production image smoke test passed"
