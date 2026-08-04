# Development Setup

## Architecture

```
Local PC:  MaMpf +  MampfSearch (API, worker, db, redis)
GPU host:  whisper :8003, embedder :8001, reranker :8002
```

The worker downloads media from MaMpf, sends audio to the remote Whisper
service, and performs chunking, embedding, and database insertion.

## Prerequisites

- The [MaMpf](https://github.com/MaMpf-HD/mampf) repository cloned locally
- An SSH account on the GPU host (only for transcription/embedding)

Copy `.env.example` to `.env` in the MampfSearch repo.

## Quick Start: Both Devcontainers

1. **Open MampfSearch in a devcontainer.**
   VS Code → *Reopen in Container*. The `mampf_dev` Docker network is created
   automatically. The API starts on `http://localhost:8000`.

2. **Open MaMpf in a devcontainer.**
   VS Code → *Reopen in Container* (separate window). The same `mampf_dev`
   network is reused.

3. **Start MaMpf.**
   Run the **Start MaMpf app** task

4. **Start the GPU tunnel** (only if you need transcription/embedding):

   ```bash
   just tunnel user@gpu-host
   ```

   Forwards ports 8001–8003 to `host.docker.internal` inside the
   MampfSearch containers.

## GPU Host Setup

On the GPU server, clone MampfSearch and run:

```bash
cp .env.gpu.example .env
docker compose -f docker/docker-compose.gpu.yml up --build
```

This starts Whisper on port 8003, the embedder on port 8001, and the reranker
on port 8002. The GPU `.env` is separate from the laptop `.env`.

## How The Devcontainers Communicate

Both devcontainers attach their app services to a single shared external
Docker network called `mampf_dev`:

```
MaMpf app       →  mampf_dev  (alias: mampf)   →  http://mampf:3000
MampfSearch api →  mampf_dev  (service: api)   →  http://api:8000
MampfSearch worker → mampf_dev                 →  reaches mampf & api
```

Docker DNS resolves `mampf` and `api` to the respective containers. No host
ports are published for this traffic. The `mampf_dev` network is created
automatically by each devcontainer's `initializeCommand`.

## What Changed In The MaMpf Repo

1. **Network attachment** (`docker/development/compose.yml`):
   the `app` service joins `mampf_dev` with alias `mampf`.

2. **Devcontainer env** (`.devcontainer/compose.devcontainer.yml`):
   sets `MAMPFSEARCH_BASE_URL=http://api:8000` and
   `MAMPF_INTERNAL_BASE_URL=http://mampf:3000` automatically.

3. **Rails host allowlist** (`config/environments/development.rb`):
   derives the allowed host from `MAMPF_INTERNAL_BASE_URL`. Defaults to `localhost:3000` in case MaMpfSearch is not needed.

4. **Media controller** (`app/controllers/media_controller.rb`):
   builds video and transcript upload URLs from `MAMPF_INTERNAL_BASE_URL`
   (falling back to `request.base_url`) so the worker receives URLs that he can access (mampf:3000/... instead of localhost:3001/...).


## Offline Development And Tests

```bash
OFFLINE_MODE=true pytest -q          # use cached model responses
just test-real-whisper <mp4-url>     # populate Whisper cache (needs tunnel)
just test-real-embedding             # populate embedding cache (needs embedder)
```

## Useful Commands

```bash
just dev                # start MampfSearch without devcontainer
just dev-down           # stop
just dev-logs           # follow API logs
just tunnel user@gpu    # GPU SSH tunnel
just test               # offline test suite
just database-migrate   # apply Alembic migrations
```

## Troubleshooting

- **Ingestion fails with `Connection refused` for `mampf:3000`**: ensure both
  devcontainers are running. Test from the worker:

  ```bash
  docker compose -f docker/docker-compose.yml exec worker curl -I http://mampf:3000/
  ```

- **Search client reports `Name or service not known` for `api`**: recreate
  the MampfSearch containers so they join `mampf_dev`:

  ```bash
  docker compose -f docker/docker-compose.yml up -d --force-recreate api worker
  ```

- **Model requests fail**: the GPU tunnel is down. `host.docker.internal` is
  used only for the SSH-forwarded GPU services (ports 8001–8003).
