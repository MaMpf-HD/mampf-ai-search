default:
    @just --list

up:
    docker network inspect mampf_dev >/dev/null 2>&1 || docker network create mampf_dev
    docker compose -f docker/compose.dev.yml up --build

down:
    docker compose -f docker/compose.dev.yml down

logs service="api worker":
    docker compose -f docker/compose.dev.yml logs -f {{service}}

tunnel remote:
    ssh -L 0.0.0.0:8001:10.44.0.15:8001 -L 0.0.0.0:8002:10.44.0.15:8002 -L 0.0.0.0:8003:10.44.0.15:8003 {{remote}}

test:
    #!/usr/bin/env bash
    set -euo pipefail
    if [ -f /.dockerenv ]; then
        # In case it runs inside the devcontainer
        python -m pytest -q
    else
        docker compose -f docker/compose.dev.yml run --rm api sh -c "pip install -q pytest && python -m pytest -q"
    fi

lint:
    python -m ruff check app tests alembic

check:
    just lint
    just test

# Preseeds transcript store, cache, and database from repository release
seed:
    @docker compose -f docker/compose.dev.yml exec -T db true 2>/dev/null || { echo "just seed needs Docker access and a running MampfSearch db: run it on the host." >&2; exit 1; }
    rm -rf {{justfile_directory()}}/data/transcripts {{justfile_directory()}}/data/cache
    mkdir -p {{justfile_directory()}}/data
    curl -fSL "https://github.com/f-buerckel/mampf-init-data/releases/download/mampfsearch-data-pr/data.zip" -o {{justfile_directory()}}/data/data.zip
    python3 -m zipfile -e {{justfile_directory()}}/data/data.zip {{justfile_directory()}}/data
    rm -f {{justfile_directory()}}/data/data.zip
    curl -fSL "https://github.com/f-buerckel/mampf-init-data/releases/download/mampfsearch-data-pr/mampfsearch.sql" | docker compose -f docker/compose.dev.yml exec -T db psql -U mampf -d mampfsearch

# Packages local transcripts, cache, and database dump into dist/
export-seed:
    mkdir -p {{justfile_directory()}}/dist
    docker compose -f docker/compose.dev.yml exec -T db pg_dump -U mampf -d mampfsearch --clean --if-exists > {{justfile_directory()}}/dist/mampfsearch.sql
    (cd {{justfile_directory()}}/data && zip -r {{justfile_directory()}}/dist/data.zip transcripts cache)
    @echo "Exported {{justfile_directory()}}/dist/mampfsearch.sql and {{justfile_directory()}}/dist/data.zip"

api-shell:
    docker compose -f docker/compose.dev.yml exec api bash

# Deletes all indexed data and recreates an empty database from the committed migrations
database-reset:
    docker compose -f docker/compose.dev.yml exec db psql -U mampf -d postgres -c "DROP DATABASE mampfsearch WITH (FORCE);"
    docker compose -f docker/compose.dev.yml exec db psql -U mampf -d postgres -c "CREATE DATABASE mampfsearch OWNER mampf;"
    docker compose -f docker/compose.dev.yml exec -T db psql -U mampf -d mampfsearch < docker/init.sql
    docker compose -f docker/compose.dev.yml exec api alembic upgrade head

database-update message="update":
    docker compose -f docker/compose.dev.yml run --rm api alembic revision --autogenerate -m "{{message}}"

database-migrate:
    docker compose -f docker/compose.dev.yml run --rm api alembic upgrade head

rebuild service="worker":
    docker compose -f docker/compose.dev.yml up -d --build --force-recreate --no-deps {{service}}

rebuild-all:
    docker compose -f docker/compose.dev.yml up -d --build --force-recreate

database-shell:
    docker compose -f docker/compose.dev.yml exec db psql -U mampf -d mampfsearch

smoke-production:
    ./scripts/smoke-production-image.sh
