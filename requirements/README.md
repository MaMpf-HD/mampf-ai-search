# Dependency locks

All `.txt` files in this directory are complete, hashed locks. Edit the `.in`
files and regenerate; never edit a lock by hand.

The project's Python version is defined in `.python-version` at the repository
root. CI and `uv venv` read it from there. The Docker base images and the lock
commands below cannot, so change them together with that file.

| Input | Lock | Installed by |
| --- | --- | --- |
| `runtime.in` | `runtime.txt` | production CPU image (API and worker) |
| `dev.in` | `dev.txt` | CI: `runtime.in` plus test and lint tools |
| `whisper.in` | `whisper.txt` | whisper and reranker servers, natively on Apple Silicon |

## Runtime and dev

Generated with Python 3.11 and pip-tools 7.5.1. Regenerate both from the
repository root with:

```bash
docker run --rm \
  --user "$(id -u):$(id -g)" \
  --env HOME=/tmp \
  --volume "$PWD:/src" \
  --workdir /src \
  python:3.11.14-slim-bookworm \
  sh -c 'python -m pip install --user pip-tools==7.5.1 && \
    python -m piptools compile --generate-hashes --strip-extras \
      --output-file=requirements/runtime.txt requirements/runtime.in && \
    python -m piptools compile --generate-hashes --strip-extras \
      --output-file=requirements/dev.txt requirements/dev.in'
```

## Whisper server

The whisper server runs natively on Apple Silicon and uses MLX, so its lock is
resolved for macOS only. pip-tools only resolves for the platform it runs on,
so this lock is generated with uv (0.13.6), which can resolve for another
platform. `uv pip compile` does not read `.python-version`, so the version is
passed explicitly.

Regenerate from the repository root, on any platform:

```bash
uv pip compile --python-platform aarch64-apple-darwin --python-version 3.11 \
  --generate-hashes --output-file requirements/whisper.txt requirements/whisper.in
```

Install on the Mac into the virtual environment:

```bash
uv pip sync --require-hashes requirements/whisper.txt
```
