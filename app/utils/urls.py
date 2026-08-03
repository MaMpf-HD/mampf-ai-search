from urllib.parse import urlsplit

LOCAL_HOSTS = {"localhost", "127.0.0.1"}


def to_container_url(url: str) -> str:
    """Replace a laptop-local hostname with Docker's host gateway."""
    parsed_url = urlsplit(url)
    if parsed_url.hostname not in LOCAL_HOSTS:
        return url

    host = "host.docker.internal"
    if parsed_url.port:
        host += f":{parsed_url.port}"

    return parsed_url._replace(netloc=host).geturl()
