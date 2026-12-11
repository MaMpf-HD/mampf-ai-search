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

The model host is an Apple Silicon Mac. Docker on macOS cannot use the Apple
GPU, so the model servers run natively. Code, models and Python live in
`/opt/mampfsearch`, owned by the admin account; the servers only read it.

```bash
sudo mkdir /opt/mampfsearch && sudo chown "$USER":staff /opt/mampfsearch
cd /opt/mampfsearch && git clone git@github.com:MaMpf-HD/mampf-ai-search.git
cd mampf-ai-search
brew install ffmpeg uv
UV_PYTHON_INSTALL_DIR=/opt/mampfsearch/python uv venv --managed-python
source .venv/bin/activate
uv pip sync --require-hashes requirements/whisper.txt
cp .env.mac.example .env
```

`uv venv` takes the Python version from `.python-version`. The Mac `.env` is
separate from the laptop `.env`.

The servers load their models from local folders only, so download each one
at a fixed revision. The repositories of our own models are private, so
`hf download` needs a read token (`hf auth login`).

```bash
hf download mlx-community/whisper-large-v3-mlx --revision <commit> \
  --local-dir /opt/mampfsearch/models/whisper-large-v3-mlx
hf download MaMpf-HD/mampf-reranker-sentences --revision <commit> \
  --local-dir /opt/mampfsearch/models/mampf-reranker-sentences
hf download MaMpf-HD/mampf-embedding-bge-m3 mampf-embedding-bge-m3-f16.gguf --revision <commit> \
  --local-dir /opt/mampfsearch/models/mampf-embedding-bge-m3
```

Whisper (port 8003) and the reranker (port 8002) run from the venv. Whisper
still downloads its alignment model per language on the first job.

```bash
PYTHONPATH=. uvicorn app.services.whisper_server:app --host 127.0.0.1 --port 8003
PYTHONPATH=. uvicorn app.services.reranker_server:app --host 127.0.0.1 --port 8002
```

`POST /rerank` takes a query and its candidate chunks, each as a list of
sentences, and returns per chunk a score for ordering and a keep score per
sentence for pruning (`app/models/reranking.py`).

The embedder (port 8001) is `llama-server` from a prebuilt llama.cpp release
(`llama-<tag>-bin-macos-arm64.tar.gz`, checksum in the release), unpacked to
`/opt/mampfsearch/llama.cpp/<tag>`. It is configured by its flags only;
`--alias` must match `EMBEDDING_MODEL_NAME` on the client side, otherwise
`/ready` reports the embedder as failed. Vectors of different models are not
comparable, so after a model change every stored chunk has to be embedded again.

```bash
/opt/mampfsearch/llama.cpp/<tag>/<path>/llama-server \
  -m /opt/mampfsearch/models/mampf-embedding-bge-m3/mampf-embedding-bge-m3-f16.gguf \
  --embedding --pooling cls --host 127.0.0.1 --port 8001 \
  -c 8192 -np 8 -b 2048 -ub 2048 --alias mampf-embedding-bge-m3 --no-webui --no-slots
```

None of the three servers has authentication, so keep them bound to
`127.0.0.1` and reach them through the SSH tunnel.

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
   sets `MAMPFSEARCH_BASE_URL=http://api:8000`. MampfSearch rewrites
   localhost URLs using `MAMPF_CONTAINER_BASE_URL`.

3. **Rails host allowlist** (`config/environments/development.rb`):
   allows the `mampf` hostname used by the shared Docker network.


## Testing

```bash
just lint                # Ruff checks
just test                # full suite; GPU tests skip when services are absent
just check               # lint and tests
just smoke-production    # build and test the production image in an isolated stack
```

Install the local lint and test dependencies with
`python -m pip install -r app/requirements.dev.txt` in Python 3.11. The
devcontainer installs these dependencies automatically.

## CI

CI runs only when requested manually. On GitHub, open the Actions tab, choose
the **CI** workflow, click **Run workflow**, select the branch to test, and
click **Run workflow**. The workflow is informational and is not a required
merge check.

## Useful Commands

```bash
just up                  # start MampfSearch without devcontainer
just down                # stop
just logs                # follow API and worker logs
just seed                # download preseed data (transcripts, cache, DB dump)
just export-seed         # package local transcripts, cache, and DB dump into dist/
just tunnel user@gpu     # GPU SSH tunnel
just test                # test suite
just check               # lint and test suite
just database-migrate    # apply Alembic migrations
```

## Note On Worker Code Reloads

Unlike the `api` service (which runs with `fastapi dev` and auto-reloads Python files on change using `watchfiles`), the `worker` service runs a persistent RQ process loop (`app/services/ingest_worker.py`) in memory. 

Code edits affecting background jobs, ingestion, chunking, or embeddings require rebuilding the worker container (`docker compose -f docker/compose.dev.yml up -d --build worker` or recreating the container) so the worker process picks up the changes.

## Troubleshooting

- **Worker does not execute new code**: The worker process does not auto-reload. Rebuild the worker container (`docker compose -f docker/compose.dev.yml up -d --build worker`).

- **Ingestion fails with `Connection refused` for `mampf:3000`**: ensure both
  devcontainers are running. Test from the worker:

  ```bash
  docker compose -f docker/compose.dev.yml exec worker curl -I http://mampf:3000/
  ```

- **Search client reports `Name or service not known` for `api`**: recreate
  the MampfSearch containers so they join `mampf_dev`:

  ```bash
  docker compose -f docker/compose.dev.yml up -d --force-recreate api worker
  ```

- **Model requests fail**: the GPU tunnel is down. `host.docker.internal` is
  used only for the SSH-forwarded GPU services (ports 8001–8003).
