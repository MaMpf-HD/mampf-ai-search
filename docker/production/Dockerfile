# syntax=docker/dockerfile:1

FROM python:3.11.14-slim-bookworm@sha256:65a93d69fa75478d554f4ad27c85c1e69fa184956261b4301ebaf6dbb0a3543d

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/opt/mampfsearch \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DEVELOPMENT=False \
    AUDIO_DIR=/var/lib/mampfsearch/audio \
    TRANSCRIPT_STORE_DIR=/var/lib/mampfsearch/transcripts \
    CACHE_DIR=/var/lib/mampfsearch/cache

ARG OS_SECURITY_REFRESH=

RUN apt-get update && \
    apt-get install -y --no-install-recommends ca-certificates ffmpeg && \
    if [ -n "${OS_SECURITY_REFRESH}" ]; then apt-get upgrade -y; fi && \
    rm -rf /var/lib/apt/lists/*

RUN groupadd --gid 10001 mampfsearch && \
    useradd --uid 10001 --gid 10001 --home-dir /opt/mampfsearch \
      --no-create-home --shell /usr/sbin/nologin mampfsearch

WORKDIR /opt/mampfsearch

COPY requirements/runtime.txt /tmp/requirements-runtime.txt
RUN python -m pip install --no-cache-dir --require-hashes \
      -r /tmp/requirements-runtime.txt && \
    python -m pip uninstall --yes setuptools wheel && \
    rm /tmp/requirements-runtime.txt

COPY --chown=root:root app ./app
COPY --chown=root:root alembic ./alembic
COPY --chown=root:root alembic.ini ./alembic.ini
COPY --chown=root:root docker/production/entrypoint.sh \
  /usr/local/bin/mampfsearch

RUN chmod 0755 /usr/local/bin/mampfsearch && \
    mkdir -p "${AUDIO_DIR}" "${TRANSCRIPT_STORE_DIR}" "${CACHE_DIR}" && \
    chown -R mampfsearch:mampfsearch /var/lib/mampfsearch && \
    python -m compileall -q app alembic

USER mampfsearch

ENTRYPOINT ["/usr/local/bin/mampfsearch"]
CMD ["api"]
