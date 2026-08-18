import time
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.config import get_settings
from app.core.security import create_api_token


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def dev_secret():
    return get_settings().MAMPF_API_SECRET


@pytest.mark.offline
def test_missing_auth_header_returns_401(client):
    response = client.post("/lesson/search", json={"query": "test", "filters": {}})
    assert response.status_code == 401
    assert response.headers.get("WWW-Authenticate") == 'Bearer error="invalid_token"'
    assert response.json() == {"detail": "Invalid authentication token"}


@pytest.mark.offline
def test_invalid_header_scheme_returns_401(client):
    response = client.post(
        "/lesson/search",
        json={"query": "test", "filters": {}},
        headers={"Authorization": "Basic dXNlcjpwYXNz"},
    )
    assert response.status_code == 401
    assert response.headers.get("WWW-Authenticate") == 'Bearer error="invalid_token"'


@pytest.mark.offline
def test_malformed_token_returns_401(client):
    response = client.post(
        "/lesson/search",
        json={"query": "test", "filters": {}},
        headers={"Authorization": "Bearer no_dots_in_token"},
    )
    assert response.status_code == 401

    response2 = client.post(
        "/lesson/search",
        json={"query": "test", "filters": {}},
        headers={"Authorization": "Bearer too.many.dots.in.token"},
    )
    assert response2.status_code == 401


@pytest.mark.offline
def test_tampered_signature_returns_401(client, dev_secret):
    valid_token = create_api_token(dev_secret, "/lesson/search")
    payload_b64, sig = valid_token.split(".")
    tampered_sig = ("0" if sig[0] != "0" else "1") + sig[1:]
    tampered_token = f"{payload_b64}.{tampered_sig}"

    response = client.post(
        "/lesson/search",
        json={"query": "test", "filters": {}},
        headers={"Authorization": f"Bearer {tampered_token}"},
    )
    assert response.status_code == 401


@pytest.mark.offline
def test_expired_token_returns_401(client, dev_secret):
    expired_token = create_api_token(
        dev_secret,
        "/lesson/search",
        expires_at=int(time.time() - 30),  # Well beyond 10s skew tolerance
    )
    response = client.post(
        "/lesson/search",
        json={"query": "test", "filters": {}},
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert response.status_code == 401


@pytest.mark.offline
def test_token_within_skew_tolerance_accepted(client, dev_secret, monkeypatch):
    from app.core.deps import get_database_session, get_openai_client

    # Allow dependency stubs so the endpoint handler can execute
    app.dependency_overrides[get_openai_client] = lambda: None
    app.dependency_overrides[get_database_session] = lambda: None

    # Monkeypatch search service to return an empty list
    from app.services import search as search_service
    monkeypatch.setattr(search_service, "hybrid_search", lambda *args, **kwargs: [])

    token_within_skew = create_api_token(
        dev_secret,
        "/lesson/search",
        expires_at=int(time.time() - 5),  # Expired by 5s, but skew tolerance is 10s
    )
    try:
        response = client.post(
            "/lesson/search",
            json={"query": "test", "filters": {}},
            headers={"Authorization": f"Bearer {token_within_skew}"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200


@pytest.mark.offline
def test_wrong_purpose_returns_401(client, dev_secret):
    wrong_purpose_token = create_api_token(
        dev_secret,
        "/lesson/search",
        purpose="other_api",
    )
    response = client.post(
        "/lesson/search",
        json={"query": "test", "filters": {}},
        headers={"Authorization": f"Bearer {wrong_purpose_token}"},
    )
    assert response.status_code == 401


@pytest.mark.offline
def test_wrong_scope_returns_401(client, dev_secret):
    # Token signed for /lesson/ingest sent to /lesson/search
    wrong_scope_token = create_api_token(
        dev_secret,
        "/lesson/ingest",
    )
    response = client.post(
        "/lesson/search",
        json={"query": "test", "filters": {}},
        headers={"Authorization": f"Bearer {wrong_scope_token}"},
    )
    assert response.status_code == 401


@pytest.mark.offline
def test_valid_token_accepted(client, dev_secret, monkeypatch):
    from app.core.deps import get_database_session, get_openai_client
    from app.services import search as search_service

    app.dependency_overrides[get_openai_client] = lambda: None
    app.dependency_overrides[get_database_session] = lambda: None
    monkeypatch.setattr(search_service, "hybrid_search", lambda *args, **kwargs: [])

    valid_token = create_api_token(dev_secret, "/lesson/search")
    try:
        response = client.post(
            "/lesson/search",
            json={"query": "test", "filters": {}},
            headers={"Authorization": f"Bearer {valid_token}"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.offline
def test_key_rotation_dual_secrets(client, monkeypatch):
    from app.core.deps import get_database_session, get_openai_client
    from app.services import search as search_service

    app.dependency_overrides[get_openai_client] = lambda: None
    app.dependency_overrides[get_database_session] = lambda: None
    monkeypatch.setattr(search_service, "hybrid_search", lambda *args, **kwargs: [])

    new_secret = "new_secret_key_with_at_least_32_characters_1"
    old_secret = "old_secret_key_with_at_least_32_characters_2"

    settings = get_settings()
    monkeypatch.setattr(settings, "MAMPF_API_SECRET", f"{new_secret},{old_secret}")

    # Token signed with OLD secret
    old_token = create_api_token(old_secret, "/lesson/search")
    # Token signed with NEW secret
    new_token = create_api_token(new_secret, "/lesson/search")

    try:
        resp_old = client.post(
            "/lesson/search",
            json={"query": "test", "filters": {}},
            headers={"Authorization": f"Bearer {old_token}"},
        )
        resp_new = client.post(
            "/lesson/search",
            json={"query": "test", "filters": {}},
            headers={"Authorization": f"Bearer {new_token}"},
        )
    finally:
        app.dependency_overrides.clear()

    assert resp_old.status_code == 200
    assert resp_new.status_code == 200


@pytest.mark.offline
def test_public_health_and_ready_unsigned(client, monkeypatch):
    from app.services import health

    monkeypatch.setattr(health, "_check_database", lambda engine: {"ok": True})
    monkeypatch.setattr(health, "_check_redis", lambda conn: {"ok": True})
    monkeypatch.setattr(health, "_check_queue", lambda conn: {"ok": True})
    monkeypatch.setattr(health, "_check_embedder", lambda client: {"ok": True})
    monkeypatch.setattr(health, "_check_reranker", lambda: {"ok": True})
    monkeypatch.setattr(health, "_check_whisper", lambda: {"ok": True})

    from app.core.deps import get_database_engine, get_openai_client, get_redis_connection

    app.dependency_overrides[get_openai_client] = lambda: None
    app.dependency_overrides[get_redis_connection] = lambda: None
    app.dependency_overrides[get_database_engine] = lambda: None

    try:
        resp_health = client.get("/health")
        resp_ready = client.get("/ready")
    finally:
        app.dependency_overrides.clear()

    assert resp_health.status_code == 200
    assert resp_health.json() == {"status": "ok"}

    assert resp_ready.status_code == 200
    assert resp_ready.json()["status"] == "ok"
