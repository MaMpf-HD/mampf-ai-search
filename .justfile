default:
    @just --list

up:
    docker network inspect mampf_dev >/dev/null 2>&1 || docker network create mampf_dev
    docker compose -f docker/docker-compose.yml up --build

down:
    docker compose -f docker/docker-compose.yml down

logs service="api worker":
    docker compose -f docker/docker-compose.yml logs -f {{service}}

tunnel remote:
    ssh -L 0.0.0.0:8001:127.0.0.1:8001 -L 0.0.0.0:8002:127.0.0.1:8002 -L 0.0.0.0:8003:127.0.0.1:8003 {{remote}}

test:
    #!/usr/bin/env bash
    set -euo pipefail
    if [ -f /.dockerenv ]; then
        # In case it runs inside the devcontainer
        OFFLINE_MODE=true python -m pytest -q
    else
        docker compose -f docker/docker-compose.yml run --rm -e OFFLINE_MODE=true api sh -c "pip install -q pytest && python -m pytest -q"
    fi

test-real-whisper url:
    docker compose -f docker/docker-compose.yml run --rm -e RUN_WHISPER_REAL=1 -e MP4_TEST_URL="{{url}}" worker pytest tests/test_whisper.py -s -v

test-real-embedding:
    docker compose -f docker/docker-compose.yml run --rm -e RUN_EMBEDDING_REAL=1 worker pytest tests/test_embedding.py -s -v

api-shell:
    docker compose -f docker/docker-compose.yml exec api bash

database-reset:
    cd ./docker && docker compose exec db psql -U mampf -d postgres -c "DROP DATABASE mampfsearch WITH (FORCE);"
    cd ./docker && docker compose exec db psql -U mampf -d postgres -c "CREATE DATABASE mampfsearch OWNER mampf;"
    cd ./docker && docker compose exec -T db psql -U mampf -d mampfsearch < init.sql
    rm -rf alembic/versions/*.py
    just database-update "init"
    just database-migrate

database-update message="update":
    cd ./docker && docker compose run --rm api alembic revision --autogenerate -m "{{message}}"

database-migrate:
    cd ./docker && docker compose run --rm api alembic upgrade head

rebuild service="worker":
    docker compose -f docker/docker-compose.yml up -d --build --force-recreate --no-deps {{service}}

rebuild-all:
    docker compose -f docker/docker-compose.yml up -d --build --force-recreate