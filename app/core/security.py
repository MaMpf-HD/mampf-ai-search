import base64
import hashlib
import hmac
import json
import secrets
import time
import logging
from typing import Any, Dict

from fastapi import Depends, HTTPException, Request, status

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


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
        logger.warning(
            "API auth rejected on %s: missing or invalid Authorization header",
            request.url.path,
        )
        raise unauthorized_exc

    token = auth_header[7:].strip()
    parts = token.split(".")
    if len(parts) != 2:
        logger.warning(
            "API auth rejected on %s: malformed token structure (expected 2 parts)",
            request.url.path,
        )
        raise unauthorized_exc

    payload_b64, signature = parts
    configured_secrets = [s.strip() for s in settings.MAMPF_API_SECRET.split(",") if s.strip()]
    if not configured_secrets:
        logger.error(
            "API auth rejected on %s: no secrets configured in MAMPF_API_SECRET",
            request.url.path,
        )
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
        logger.warning(
            "API auth rejected on %s: signature verification failed",
            request.url.path,
        )
        raise unauthorized_exc

    # Restore base64url padding and parse JSON payload
    try:
        padding_needed = (-len(payload_b64)) % 4
        payload_b64_padded = payload_b64 + ("=" * padding_needed)
        payload_bytes = base64.urlsafe_b64decode(payload_b64_padded.encode("ascii"))
        payload = json.loads(payload_bytes.decode("utf-8"))
    except Exception as exc:
        logger.warning(
            "API auth rejected on %s: failed to decode/parse token payload: %s",
            request.url.path,
            exc,
        )
        raise unauthorized_exc

    if not isinstance(payload, dict):
        logger.warning(
            "API auth rejected on %s: token payload is not a JSON object",
            request.url.path,
        )
        raise unauthorized_exc

    # Verify purpose
    if payload.get("purpose") != "mampfsearch_api":
        logger.warning(
            "API auth rejected on %s: invalid purpose '%s'",
            request.url.path,
            payload.get("purpose"),
        )
        raise unauthorized_exc

    # Verify scope (binds token to the targeted endpoint path)
    if payload.get("scope") != request.url.path:
        logger.warning(
            "API auth rejected on %s: scope mismatch (token scope: '%s')",
            request.url.path,
            payload.get("scope"),
        )
        raise unauthorized_exc

    # Verify expiration (accounting for clock-skew tolerance)
    expires_at = payload.get("expires_at")
    if not isinstance(expires_at, (int, float)):
        logger.warning(
            "API auth rejected on %s: missing or invalid expires_at field",
            request.url.path,
        )
        raise unauthorized_exc

    if expires_at <= (time.time() - settings.MAMPF_API_SKEW):
        logger.warning(
            "API auth rejected on %s: token expired at %s (current time: %s, skew: %ds)",
            request.url.path,
            expires_at,
            int(time.time()),
            settings.MAMPF_API_SKEW,
        )
        raise unauthorized_exc

    logger.debug(
        "API auth validated for %s (nonce: %s)",
        request.url.path,
        payload.get("nonce"),
    )
    return payload
