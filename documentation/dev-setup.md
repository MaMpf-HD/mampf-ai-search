# Development Environment Network Architecture

## Config Requirements:

### A. Remote Server SSH Config:
The remote server must allow the SSH daemon to bind reverse tunnels to specific internal network interfaces (rather than just 127.0.0.1).

    File: /etc/ssh/sshd_config

    Setting: GatewayPorts clientspecified

    (Requires sudo systemctl restart ssh after modification).

### B. Local MaMpf Container:

The MaMpf container needs a DNS entry to route to the hosts interface.

    File: docker/development/compose.yml

    extra_hosts:
        - "host.docker.internal:host-gateway"

### C. MaMpfSearch Remote Docker compose

The API container needs a DNS entry to route to the hosts interface.

    File: docker/docker-compose.yml

    extra_hosts:
        - "host.docker.internal:host-gateway"
        
## Automated Connection Script:
Developers use the following connection script to automatically map the tunnel. This script dynamically queries the remote server for its active Docker Bridge IP. This removes the need to hardcode the -R bind ip addresse, which may change after docker restarts.

```bash
#!/bin/bash

REMOTE_USER="user"
REMOTE_HOST="server"
REMOTE_NETWORK_NAME="mampfsearch_network"

REMOTE_IP=$(ssh $REMOTE_USER@$REMOTE_HOST "docker network inspect $REMOTE_NETWORK_NAME --format '{{(index .IPAM.Config 0).Gateway}}'")

echo "Remote Docker IP is: $REMOTE_IP"
echo "Starting tunnel..."

ssh \
  -L 0.0.0.0:8000:127.0.0.1:8000 \
  -R $REMOTE_IP:3001:127.0.0.1:3001 \
  $REMOTE_USER@$REMOTE_HOST
```

## Example packet trace:
To understand the lifecycle of a request, below is the exact hop-by-hop trace of network packets traveling in both directions:

Trace 1: Local MaMpf container calling Remote API (Forward Tunnel -L)

Scenario: MaMpf sends a search query to the remote FastAPI service.

    Local Container Routing: Rails makes a request to http://host.docker.internal:8000/lesson/search. The container checks its internal /etc/hosts file (injected by host-gateway), translates the hostname to the dynamic host bridge IP (e.g., 172.21.0.1), and routes the packet out of the container.

    Local Host Intercept: The packet arrives on the local laptop's host OS. Because the connection script utilized -L 0.0.0.0:8000..., the local SSH client is actively listening on all local interfaces on port 8000. SSH intercepts the packet.

    Tunnel Transport: The SSH client encrypts the packet and sends it across the internet to the remote server.

    Remote Delivery: The remote SSH daemon (sshd) receives the packet, decrypts it, and fulfills the -L rule's destination argument (...:127.0.0.1:8000). It drops the packet onto the remote server's private localhost on port 8000.

    Container Ingestion: The remote Docker daemon, configured via docker-compose.yml to bind 8000:8000, captures the packet from localhost and delivers it to the FastAPI server.

Trace 2: Remote MaMpfsearch calling local MaMpf (Reverse Tunnel -R)

Scenario: The remote AI Container (Whisper) downloads a video file stored locally on the developer's machine.

    Remote Container Routing: The Python code requests http://host.docker.internal:3001/video.mp4. The container translates host.docker.internal to the remote server's active Docker bridge IP (e.g., 172.18.0.1) and routes the packet to the remote host OS.

    Remote Host Intercept: Thanks to GatewayPorts clientspecified and the dynamic connection script (-R $REMOTE_IP:3001...), the remote sshd process is explicitly allowed to listen on the Docker bridge interface. It intercepts the HTTP request on port 3001.

    Tunnel Transport: The SSH daemon encrypts the packet and fires it back down the reverse tunnel to the developer's laptop.

    Local Delivery: The local laptop's SSH client receives the packet, decrypts it, and fulfills the -R destination argument (...:127.0.0.1:3001), dropping it safely onto the local loopback interface.

    MaMpf response: Docker intercepts the request on 127.0.0.1:8000 since we bound port 8000. MaMpf receives the request and immediately serves the requested video file back through the reverse tunnel.
    

## Application-Level URL Translation (Development Mode)

Because the local MaMpf app and the remote API exist in completely isolated environments, they have fundamentally different definitions of localhost.

When MaMpf runs locally in development, it creates urls like this: http://localhost:3001/uploads/video.mp4 and passes this URL to the API.

If the remote AI services attempt to download a file from localhost, the request will loop back into the AI container itself and fail.

Therefore we currently intercept those requests when running in development and replace them with the host.docker.internal record to force the api to route the download request to the containers gateway. From there, the SSH daemon catches the request and routes it safely down the reverse tunnel (-R) back to the developer's local machine:

```py
# File: app/endpoints/ingest.py
if settings.DEVELOPMENT:
    dev_host = "host.docker.internal" 
    video_url = video_url.replace("http://localhost", f"http://{dev_host}") \
                         .replace("http://127.0.0.1", f"http://{dev_host}")
```

This is not very pretty and should not be there in production. To fix the root cause maybe change the MaMpf Rails config to serve files on host.docker.internal instead of localhost during development.

Because of this, host.docker.internal also has to be added as an allowed host in the rails config so rails allows requests from the external api:

```
  # File: config/environments/development.rb
  # In development, the remote api communicates with local MaMpf using its host.docker.internal gateway which is routed to the local app using an ssh-tunnel. Therfore wel need to allow that host to make requests.
  config.hosts << "host.docker.internal"
```