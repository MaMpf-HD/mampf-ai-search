from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import health


def _stub_components(monkeypatch):
    monkeypatch.setattr(health, "_check_database", lambda engine: {"ok": True})
    monkeypatch.setattr(health, "_check_redis", lambda conn: {"ok": True})
    monkeypatch.setattr(health, "_check_queue", lambda conn: {"ok": True})
    monkeypatch.setattr(health, "_check_embedder", lambda client: {"ok": True})
    monkeypatch.setattr(health, "_check_whisper", lambda: {"ok": True})


@pytest.mark.offline
def test_health_liveness():
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.offline
@pytest.mark.parametrize(("served", "ok"), [("expected-model", True), ("other-model", False)])
def test_embedder_check_requires_the_configured_model(monkeypatch, served, ok):
    monkeypatch.setattr(health.settings, "EMBEDDING_MODEL_NAME", "expected-model")
    client = SimpleNamespace(
        models=SimpleNamespace(list=lambda timeout: SimpleNamespace(data=[SimpleNamespace(id=served)])),
        embeddings=SimpleNamespace(create=lambda **kwargs: None),
    )

    result = health._check_embedder(client)

    assert result["ok"] is ok
    if not ok:
        assert "other-model" in result["error"]


@pytest.mark.offline
def test_build_readiness_ok(monkeypatch):
    _stub_components(monkeypatch)

    result = health.build_readiness(
        openai_client=None,
        redis_connection=None,
        database_engine=None,
    )

    assert result["status"] == "ok"
    assert result["capabilities"] == {"ingest": True}
    assert set(result["components"]) == {
        "database", "redis", "queue", "embedder", "whisper",
    }


@pytest.mark.offline
def test_build_readiness_dev_mode_gpu_down_keeps_capabilities(monkeypatch):
    _stub_components(monkeypatch)
    monkeypatch.setattr(health.settings, "DEVELOPMENT", True)
    monkeypatch.setattr(health, "_check_whisper", lambda: {"ok": False, "error": "offline"})
    monkeypatch.setattr(health, "_check_embedder", lambda client: {"ok": False, "error": "offline"})

    result = health.build_readiness(
        openai_client=None,
        redis_connection=None,
        database_engine=None,
    )

    assert result["capabilities"] == {"ingest": True}


@pytest.mark.offline
def test_build_readiness_dev_mode_db_down_disables_capabilities(monkeypatch):
    _stub_components(monkeypatch)
    monkeypatch.setattr(health.settings, "DEVELOPMENT", True)
    monkeypatch.setattr(health, "_check_database", lambda engine: {"ok": False, "error": "db down"})

    result = health.build_readiness(
        openai_client=None,
        redis_connection=None,
        database_engine=None,
    )

    assert result["capabilities"] == {"ingest": False}


@pytest.mark.offline
def test_build_readiness_prod_whisper_down_disables_ingest(monkeypatch):
    _stub_components(monkeypatch)
    monkeypatch.setattr(health.settings, "DEVELOPMENT", False)
    monkeypatch.setattr(health, "_check_whisper", lambda: {"ok": False})

    result = health.build_readiness(
        openai_client=None,
        redis_connection=None,
        database_engine=None,
    )

    assert result["status"] == "down"
    assert result["capabilities"] == {"ingest": False}


@pytest.mark.offline
def test_build_readiness_prod_all_down(monkeypatch):
    _stub_components(monkeypatch)
    monkeypatch.setattr(health.settings, "DEVELOPMENT", False)
    monkeypatch.setattr(health, "_check_whisper", lambda: {"ok": False})
    monkeypatch.setattr(health, "_check_queue", lambda conn: {"ok": False})

    result = health.build_readiness(
        openai_client=None,
        redis_connection=None,
        database_engine=None,
    )

    assert result["status"] == "down"
    assert result["capabilities"] == {"ingest": False}


@pytest.mark.offline
def test_ready_endpoint_reports_capabilities(monkeypatch):
    _stub_components(monkeypatch)

    from app.core.deps import get_database_engine, get_openai_client, get_redis_connection

    app.dependency_overrides[get_openai_client] = lambda: None
    app.dependency_overrides[get_redis_connection] = lambda: None
    app.dependency_overrides[get_database_engine] = lambda: None
    try:
        response = TestClient(app).get("/ready")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"status", "capabilities", "components"}
    assert body["status"] == "ok"
    assert body["capabilities"] == {"ingest": True}


@pytest.mark.offline
def test_upstream_error_returns_503_json(monkeypatch):
    import app.endpoints.database as endpoint_db
    from app.core.config import get_settings
    from app.core.exceptions import DatabaseError
    from app.core.security import create_api_token

    def raise_database_error(*args, **kwargs):
        raise DatabaseError("database connection lost")

    monkeypatch.setattr(endpoint_db, "get_all_media_rails_ids", raise_database_error)
    token = create_api_token(get_settings().MAMPF_API_SECRET, "/lesson/list")
    try:
        response = TestClient(app).post(
            "/lesson/list",
            headers={"Authorization": f"Bearer {token}"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json() == {"detail": "database connection lost"}


@pytest.mark.offline
def test_unhandled_exception_returns_500_json(monkeypatch):
    import app.endpoints.database as endpoint_db
    from app.core.config import get_settings
    from app.core.security import create_api_token

    def raise_runtime_error(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(endpoint_db, "get_all_media_rails_ids", raise_runtime_error)
    token = create_api_token(get_settings().MAMPF_API_SECRET, "/lesson/list")
    try:
        response = TestClient(app, raise_server_exceptions=False).post(
            "/lesson/list",
            headers={"Authorization": f"Bearer {token}"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}