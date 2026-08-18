import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any, Dict

from fastapi import Depends, HTTPException, Request, status

from app.core.config import Settings, get_settings


def create_api_token(
    secret: str,
    scope: str,
    ttl: int = 60,
    nonce: str | None = None,
    purpose: str = "mampfsearch_api",
    expires_at: int | None = None,
) -> str:
    """
    Generate an HMAC-SHA256 signed Bearer token matching the MaMpf SearchApiToken specification.
    Format: <base64url(json_payload)>.<hex_hmac_sha256> (unpadded base64url).
    """
    payload = {
        "purpose": purpose,
        "scope": scope,
        "expires_at": expires_at if expires_at is not None else int(time.time() + ttl),
        "nonce": nonce or secrets.token_hex(8),
    }
    payload_json = json.dumps(payload, separators=(",", ":"))
    payload_b64 = base64.urlsafe_b64encode(payload_json.encode("utf-8")).decode("ascii").rstrip("=")
    signature = hmac.new(
        secret.encode("utf-8"),
        payload_b64.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    return f"{payload_b64}.{signature}"


def require_api_token(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """
    FastAPI dependency enforcing short-lived HMAC Bearer token authentication on protected endpoints.
    Verifies signature, purpose, scope binding (request path), and expiration with clock-skew tolerance.
    """
    auth_header = request.headers.get("Authorization")
    unauthorized_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid authentication token",
        headers={"WWW-Authenticate": 'Bearer error="invalid_token"'},
    )

    if not auth_header or not auth_header.startswith("Bearer "):
        raise unauthorized_exc

    token = auth_header[7:].strip()
    parts = token.split(".")
    if len(parts) != 2:
        raise unauthorized_exc

    payload_b64, signature = parts
    configured_secrets = [s.strip() for s in settings.MAMPF_API_SECRET.split(",") if s.strip()]
    if not configured_secrets:
        raise unauthorized_exc

    # Check signature against configured secrets (supports zero-downtime key rotation)
    valid_signature = False
    for secret in configured_secrets:
        expected_sig = hmac.new(
            secret.encode("utf-8"),
            payload_b64.encode("ascii"),
            hashlib.sha256,
        ).hexdigest()
        if secrets.compare_digest(expected_sig, signature):
            valid_signature = True
            break

    if not valid_signature:
        raise unauthorized_exc

    # Restore base64url padding and parse JSON payload
    try:
        padding_needed = (-len(payload_b64)) % 4
        payload_b64_padded = payload_b64 + ("=" * padding_needed)
        payload_bytes = base64.urlsafe_b64decode(payload_b64_padded.encode("ascii"))
        payload = json.loads(payload_bytes.decode("utf-8"))
    except Exception:
        raise unauthorized_exc

    if not isinstance(payload, dict):
        raise unauthorized_exc

    # Verify purpose
    if payload.get("purpose") != "mampfsearch_api":
        raise unauthorized_exc

    # Verify scope (binds token to the targeted endpoint path)
    if payload.get("scope") != request.url.path:
        raise unauthorized_exc

    # Verify expiration (accounting for clock-skew tolerance)
    expires_at = payload.get("expires_at")
    if not isinstance(expires_at, (int, float)):
        raise unauthorized_exc

    if expires_at <= (time.time() - settings.MAMPF_API_SKEW):
        raise unauthorized_exc

    return payload
