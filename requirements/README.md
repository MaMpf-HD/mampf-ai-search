# Dependency locks

`runtime.in` contains the direct dependencies installed in the production CPU
image. `dev.in` adds the local test and lint tools. The corresponding `.txt`
files are complete, hashed locks generated with Python 3.11 and pip-tools
7.5.1.

Regenerate both locks from the repository root with:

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

Regenerate and review the locks whenever a direct dependency or the production
Python version changes.
