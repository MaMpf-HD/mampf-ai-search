# Agent Instructions

## Runtime

- This is a single Python 3.11 FastAPI service; `app/main.py` is the application entrypoint and mounts the `/lesson` search, ingest, and database routers.
- The API is used by a webapp that runs on a different server in production and during development in a local docker container. The other webapp called MaMpf is a ruby on rails application that uses the api to upload video which get transcribed and ingested to enable a hybrid search over the content.
- The development runtime is `docker/compose.dev.yml`: API, PostgreSQL with
  pgvector, Redis, and the CPU-only ingestion worker. GPU-backed model services
  are configured as external HTTP endpoints.
- The production-like runtime is `docker/compose.production.yml` and uses the
  immutable application image for the API, worker, and one-shot migrations.
- Development Compose requires a root `.env` because the database and API
  services load it with `env_file`; do not commit it.
- The development API and worker require the shared external `mampf_dev`
  network; `just up` and both devcontainers create it automatically.
- The development API container runs `alembic upgrade head` before starting
  `fastapi dev`, so schema changes must be compatible with startup migrations.
- Development networking and SSH tunnel assumptions are documented in `documentation/dev-setup.md`; MaMpf is reached through the shared `mampf_dev` Docker network, while `host.docker.internal` is retained only for SSH-tunneled GPU services.

## Commands

- Start or rebuild the development stack with
  `docker compose -f docker/compose.dev.yml up --build`.
- Use `just database-update "message"` to autogenerate a migration and `just database-migrate` to apply migrations; both recipes execute Alembic inside the API container.
- `just database-reset` is destructive: it drops and recreates the `mampfsearch` database, removes local migration files, then recreates and applies the initial schema.
- Run tests with `just test`. Inside the devcontainer, `pytest` can also be run directly (e.g. `pytest tests/test_config.py -q`). Tests automatically detect GPU service readiness and skip live integration tests cleanly when offline.
- While the API container auto-reloads via `fastapi dev`, the background worker
  runs a persistent RQ process (`app/services/ingest_worker.py`) without file
  watching. Any code changes affecting ingestion, chunking, or background jobs
  require rebuilding the worker (`just rebuild worker` or
  `docker compose -f docker/compose.dev.yml up -d --build worker`).
- No repository lint, formatter, typecheck, CI workflow, or codegen command is configured; do not assume one exists.

## Data And Migrations

- `data/`, `tests/data/*.json`, and `alembic/versions/` are ignored; generated caches and migrations are local artifacts unless the project workflow explicitly asks otherwise.
- Database initialization requiring pgvector is in `docker/init.sql`; use the Compose PostgreSQL service rather than a generic local PostgreSQL instance for integration work.
