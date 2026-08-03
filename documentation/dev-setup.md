# Development Setup

## Architecture

Development deliberately separates the application from GPU hardware:

```
Local pc runs: 
MaMpf, API, worker, redis & postgres.

GPU server runs:
whisper-server :8003,
reranker :8002
embedder: 8001
```

The local worker downloads media from local MaMpf, sends audio to the remote
Whisper service, receives the transcription, and performs chunking, embedding,
and database insertion. The GPU host never needs to call back into the laptop.
Only forward SSH tunnels are required. There is no reverse tunnel, dynamic
Docker bridge lookup, `GatewayPorts` setting, or remote worker dependency on
local Rails URLs.

## WhisperX Is An HTTP Service

WhisperX remains in-process on the GPU server. The GPU service exposes an async
`/submit` and `/result/{job_id}` endpoint. A worker waits for the background
job through short polling requests rather than holding one multi-minute HTTP
connection open. If a tunnel briefly drops, the transcription continues on the
GPU host and polling can resume.

This is an intentional architectural choice. WhisperX, embeddings, and
reranking are treated as pluggable GPU services so the raw application logic
has no CUDA or model dependency. GPU capacity can therefore be outsourced to a
different workstation, lab server, or cloud provider by changing service URLs,
without moving the API, worker, database, or MaMpf. In production, the same
interfaces can use Docker DNS or loopback; the model inference itself remains
unchanged and the transport overhead is negligible beside transcription.

## Prerequisites

- Docker Compose on the laptop
- An SSH account on the GPU host
- The MaMpf Rails repository available locally
- `just` (optional, but recommended)

Copy `.env.example` to `.env` and adjust credentials or hostnames as needed.

## Start The Local Stack

Start the API, CPU-only worker, Redis, and PostgreSQL:

```bash
just dev
```

The API is available at `http://localhost:8000`. The MaMpf development
container should publish port `3001` on the laptop.

## Start The GPU Services

On the GPU host, clone this repository and create its own `.env`. Start:

```bash
docker compose -f docker/docker-compose.gpu.yml up --build
```

This starts only WhisperX, the embedder, and the reranker. It does not need
the local database, Redis, Rails application, or main API.

## Open The SSH Tunnel

From the laptop, replace the remote argument with your SSH destination:

```bash
just tunnel user@gpu-host
```

The tunnel forwards ports 8001, 8002, and 8003. It binds on the host gateway
so Docker containers can reach it through `host.docker.internal`. No SSH daemon
configuration changes are required on the GPU server.

## MaMpf Configuration

The MaMpf repository remains a separate project. Its development compose file
should include:

```yaml
extra_hosts:
  - "host.docker.internal:host-gateway"
```

It should publish MaMpf's development port, for example `3001:3001`, and its
Rails development environment should allow `host.docker.internal`:

```ruby
config.hosts << "host.docker.internal"
```

Ideally MaMpf generates media and transcript URLs using
`host.docker.internal:3001`. MampfSearch also contains a small unconditional
safety-net conversion from `localhost` or `127.0.0.1` to
`host.docker.internal` for URLs consumed by Docker containers. Public URLs are
left unchanged.

## Offline Development And Tests

Set `OFFLINE_MODE=true` to prevent model requests. Cached transcription,
embedding, and reranking responses are used when present; a missing entry
raises a clear cache-miss error instead of attempting a network request.

```bash
OFFLINE_MODE=true pytest -q
```

Normal development (`DEVELOPMENT=true`, `OFFLINE_MODE=false`) reads existing
cache entries and stores successful remote responses under `data/cache/`.
Production (`DEVELOPMENT=false`) bypasses this disk cache entirely.

To populate model caches, keep the tunnel open and run the real test recipes:

```bash
just test-real-whisper https://example/video.mp4
just test-real-embedding
```

The generated test fixtures are ignored by Git.

## Useful Commands

```bash
just dev           # start local services
just dev-down     # stop local services
just dev-logs     # follow API logs
just tunnel user@gpu-host
just test          # offline test suite
just database-migrate
```
