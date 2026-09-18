#!/usr/bin/env bash
set -e

# Grant the `app` user access to the Docker socket so `just` recipes that
# shell out to `docker compose` (e.g. `just test`) work from inside the
# devcontainer. The socket is mounted at /var/run/docker-host.sock and is
# owned by the host's docker group, whose gid varies per machine, so we add
# `app` to whatever group currently owns the socket.
if [ -S /var/run/docker-host.sock ]; then
  gid=$(stat -c '%g' /var/run/docker-host.sock 2>/dev/null || true)
  if [ -n "$gid" ] && [ "$gid" != "0" ] \
    && ! id -G app | tr ' ' '\n' | grep -qx "$gid"; then
    if ! getent group "$gid" >/dev/null 2>&1; then
      sudo groupadd -g "$gid" docker-host || true
    fi
    sudo usermod -aG "$gid" app || true
  fi
fi

pip install -r app/requirements.dev.txt
