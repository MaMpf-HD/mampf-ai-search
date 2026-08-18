# Agent Instructions

## Runtime

- This is a single Python 3.11 FastAPI service; `app/main.py` is the application entrypoint and mounts the `/lesson` search, ingest, and database routers.
- The API is used by a webapp that runs on a different server in production and during development in a local docker container. The other webapp called MaMpf is a ruby on rails application that uses the api to upload video which get transcribed and ingested to enable a hybrid search over the content.
- The normal runtime is `docker/docker-compose.yml`: API, PostgreSQL with pgvector, Redis, GPU-backed embedding/reranking vLLM servers, and the Whisper worker run as separate services.
- Compose requires a root `.env` because the database and API services load it with `env_file`; do not commit it.
- The API and worker also require the shared external `mampf_dev` network; `just dev` and both devcontainers create it automatically.
- The API container runs `alembic upgrade head` before starting `fastapi dev`, so schema changes must be compatible with startup migrations.
- Development networking and SSH tunnel assumptions are documented in `documentation/dev-setup.md`; MaMpf is reached through the shared `mampf_dev` Docker network, while `host.docker.internal` is retained only for SSH-tunneled GPU services.

## Commands

- Start or rebuild the full stack with `docker compose -f docker/docker-compose.yml up --build`.
- Use `just database-update "message"` to autogenerate a migration and `just database-migrate` to apply migrations; both recipes execute Alembic inside the API container.
- `just database-reset` is destructive: it drops and recreates the `mampfsearch` database, removes local migration files, then recreates and applies the initial schema.
- Run tests with `just test`. Inside the devcontainer, `pytest` can also be run directly (e.g. `pytest tests/test_config.py -q`).
- Tests use ignored files under `tests/data/`. Run the real Whisper test first with `just test-real-whisper <url>` (or `RUN_WHISPER_REAL=1` and `MP4_TEST_URL=...` in the Whisper container) to create the transcript cache; the chunking and embedding tests consume that cache.
- The embedding integration test is opt-in with `just test-real-embedding` (or `RUN_EMBEDDING_REAL=1`) and needs the embedder service; it writes the embedding cache used by later work.
- No repository lint, formatter, typecheck, CI workflow, or codegen command is configured; do not assume one exists.

## Data And Migrations

- `data/`, `tests/data/*.json`, and `alembic/versions/` are ignored; generated caches and migrations are local artifacts unless the project workflow explicitly asks otherwise.
- Database initialization requiring pgvector is in `docker/init.sql`; use the Compose PostgreSQL service rather than a generic local PostgreSQL instance for integration work.
