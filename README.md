# MaMpfSearch

MaMpfSearch provides hybrid search and ingestion for MaMpf lecture media.

The recommended development setup runs MaMpf, the API, the CPU-only worker,
Redis, and PostgreSQL locally. WhisperX, embeddings, and reranking are
pluggable HTTP model services on a GPU host. This keeps the application logic
independent of a particular GPU provider and also permits offline development
with cached model responses.

See [`documentation/dev-setup.md`](documentation/dev-setup.md) for setup and
run `just` to list the available commands.
