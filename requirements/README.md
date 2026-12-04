# Dependency locks

All `.txt` files in this directory are complete, hashed locks. Edit the `.in`
files and regenerate; never edit a lock by hand.

| Input | Lock | Installed by |
| --- | --- | --- |
| `runtime.in` | `runtime.txt` | production CPU image (API and worker) |
| `dev.in` | `dev.txt` | CI: `runtime.in` plus test and lint tools |
| `whisper.in` | `whisper.txt` | whisper server, on the NVIDIA image and natively on Apple Silicon |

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

The whisper server runs on two platforms with different packages: CUDA
libraries on Linux, MLX on macOS. pip-tools only resolves for the platform it
runs on, so this lock is generated with uv (0.13.6), which resolves for all
platforms at once and marks platform-specific packages. It covers Python 3.10
and newer.

Regenerate from the repository root, on any platform:

```bash
uv pip compile --universal --python-version 3.10 --generate-hashes \
  --output-file requirements/whisper.txt requirements/whisper.in
```

Install on the Mac into the virtual environment:

```bash
uv pip sync --require-hashes requirements/whisper.txt
```

`docker/Dockerfile.whisper-server` installs the same file with
`pip install --require-hashes`.
