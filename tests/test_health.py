import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import health


def _stub_components(monkeypatch):
    monkeypatch.setattr(health, "_check_database", lambda engine: {"ok": True})
    monkeypatch.setattr(health, "_check_redis", lambda conn: {"ok": True})
    monkeypatch.setattr(health, "_check_queue", lambda conn: {"ok": True})
    monkeypatch.setattr(health, "_check_embedder", lambda client: {"ok": True})
    monkeypatch.setattr(health, "_check_reranker", lambda: {"ok": True})
    monkeypatch.setattr(health, "_check_whisper", lambda: {"ok": True})


@pytest.mark.offline
def test_health_liveness():
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.offline
def test_build_readiness_ok(monkeypatch):
    _stub_components(monkeypatch)

    result = health.build_readiness(
        openai_client=None,
        redis_connection=None,
        database_engine=None,
    )

    assert result["status"] == "ok"
    assert result["capabilities"] == {"search": True, "ingest": True}
    assert set(result["components"]) == {
        "database", "redis", "queue", "embedder", "reranker", "whisper",
    }


@pytest.mark.offline
def test_build_readiness_dev_mode_gpu_down_keeps_capabilities(monkeypatch):
    _stub_components(monkeypatch)
    monkeypatch.setattr(health.settings, "DEVELOPMENT", True)
    monkeypatch.setattr(health, "_check_reranker", lambda: {"ok": False, "error": "offline"})
    monkeypatch.setattr(health, "_check_whisper", lambda: {"ok": False, "error": "offline"})
    monkeypatch.setattr(health, "_check_embedder", lambda client: {"ok": False, "error": "offline"})

    result = health.build_readiness(
        openai_client=None,
        redis_connection=None,
        database_engine=None,
    )

    assert result["capabilities"] == {"search": True, "ingest": True}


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

    assert result["capabilities"] == {"search": False, "ingest": False}


@pytest.mark.offline
def test_build_readiness_prod_reranker_down_disables_search(monkeypatch):
    _stub_components(monkeypatch)
    monkeypatch.setattr(health.settings, "DEVELOPMENT", False)
    monkeypatch.setattr(health, "_check_reranker", lambda: {"ok": False})

    result = health.build_readiness(
        openai_client=None,
        redis_connection=None,
        database_engine=None,
    )

    assert result["status"] == "degraded"
    assert result["capabilities"] == {"search": False, "ingest": True}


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

    assert result["status"] == "degraded"
    assert result["capabilities"] == {"search": True, "ingest": False}


@pytest.mark.offline
def test_build_readiness_prod_all_down(monkeypatch):
    _stub_components(monkeypatch)
    monkeypatch.setattr(health.settings, "DEVELOPMENT", False)
    monkeypatch.setattr(health, "_check_reranker", lambda: {"ok": False})
    monkeypatch.setattr(health, "_check_whisper", lambda: {"ok": False})
    monkeypatch.setattr(health, "_check_queue", lambda conn: {"ok": False})

    result = health.build_readiness(
        openai_client=None,
        redis_connection=None,
        database_engine=None,
    )

    assert result["status"] == "down"
    assert result["capabilities"] == {"search": False, "ingest": False}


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
    assert body["capabilities"] == {"search": True, "ingest": True}


@pytest.mark.offline
def test_upstream_error_returns_503_json(monkeypatch):
    from app.endpoints import search
    from app.core.config import get_settings
    from app.core.deps import get_database_session
    from app.core.exceptions import EmbeddingError
    from app.core.security import create_api_token

    def raise_embedding_error(*args, **kwargs):
        raise EmbeddingError("embedder down")

    monkeypatch.setattr(search, "hybrid_search", raise_embedding_error)
    token = create_api_token(get_settings().MAMPF_API_SECRET, "/lesson/search")
    app.dependency_overrides[get_database_session] = lambda: None
    try:
        response = TestClient(app).post(
            "/lesson/search",
            json={"query": "health", "filters": {}},
            headers={"Authorization": f"Bearer {token}"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json() == {"detail": "embedder down"}


@pytest.mark.offline
def test_unhandled_exception_returns_500_json(monkeypatch):
    from app.endpoints import search
    from app.core.config import get_settings
    from app.core.deps import get_database_session
    from app.core.security import create_api_token

    def raise_runtime_error(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(search, "hybrid_search", raise_runtime_error)
    token = create_api_token(get_settings().MAMPF_API_SECRET, "/lesson/search")
    app.dependency_overrides[get_database_session] = lambda: None
    try:
        response = TestClient(app, raise_server_exceptions=False).post(
            "/lesson/search",
            json={"query": "health", "filters": {}},
            headers={"Authorization": f"Bearer {token}"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}