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
    response = client.post("/lesson/list")
    assert response.status_code == 401
    assert response.headers.get("WWW-Authenticate") == 'Bearer error="invalid_token"'
    assert response.json() == {"detail": "Invalid authentication token"}


@pytest.mark.offline
def test_invalid_header_scheme_returns_401(client):
    response = client.post(
        "/lesson/list",
        headers={"Authorization": "Basic dXNlcjpwYXNz"},
    )
    assert response.status_code == 401
    assert response.headers.get("WWW-Authenticate") == 'Bearer error="invalid_token"'


@pytest.mark.offline
def test_malformed_token_returns_401(client):
    response = client.post(
        "/lesson/list",
        headers={"Authorization": "Bearer no_dots_in_token"},
    )
    assert response.status_code == 401

    response2 = client.post(
        "/lesson/list",
        headers={"Authorization": "Bearer too.many.dots.in.token"},
    )
    assert response2.status_code == 401


@pytest.mark.offline
def test_tampered_signature_returns_401(client, dev_secret):
    valid_token = create_api_token(dev_secret, "/lesson/list")
    payload_b64, sig = valid_token.split(".")
    tampered_sig = ("0" if sig[0] != "0" else "1") + sig[1:]
    tampered_token = f"{payload_b64}.{tampered_sig}"

    response = client.post(
        "/lesson/list",
        headers={"Authorization": f"Bearer {tampered_token}"},
    )
    assert response.status_code == 401


@pytest.mark.offline
def test_expired_token_returns_401(client, dev_secret):
    expired_token = create_api_token(
        dev_secret,
        "/lesson/list",
        expires_at=int(time.time() - 30),  # Well beyond 10s skew tolerance
    )
    response = client.post(
        "/lesson/list",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert response.status_code == 401


@pytest.mark.offline
def test_token_within_skew_tolerance_accepted(client, dev_secret, monkeypatch):
    import app.endpoints.database as endpoint_db

    monkeypatch.setattr(endpoint_db, "get_all_media_rails_ids", lambda: [1, 2, 3])

    token_within_skew = create_api_token(
        dev_secret,
        "/lesson/list",
        expires_at=int(time.time() - 5),  # Expired by 5s, but skew tolerance is 10s
    )
    response = client.post(
        "/lesson/list",
        headers={"Authorization": f"Bearer {token_within_skew}"},
    )

    assert response.status_code == 200
    assert response.json() == {"media_rails_ids": [1, 2, 3]}


@pytest.mark.offline
def test_wrong_purpose_returns_401(client, dev_secret):
    wrong_purpose_token = create_api_token(
        dev_secret,
        "/lesson/list",
        purpose="other_api",
    )
    response = client.post(
        "/lesson/list",
        headers={"Authorization": f"Bearer {wrong_purpose_token}"},
    )
    assert response.status_code == 401


@pytest.mark.offline
def test_wrong_scope_returns_401(client, dev_secret):
    # Token signed for /lesson/ingest sent to /lesson/list
    wrong_scope_token = create_api_token(
        dev_secret,
        "/lesson/ingest",
    )
    response = client.post(
        "/lesson/list",
        headers={"Authorization": f"Bearer {wrong_scope_token}"},
    )
    assert response.status_code == 401


@pytest.mark.offline
def test_valid_token_accepted(client, dev_secret, monkeypatch):
    import app.endpoints.database as endpoint_db

    monkeypatch.setattr(endpoint_db, "get_all_media_rails_ids", lambda: [10, 20])

    valid_token = create_api_token(dev_secret, "/lesson/list")
    response = client.post(
        "/lesson/list",
        headers={"Authorization": f"Bearer {valid_token}"},
    )

    assert response.status_code == 200
    assert response.json() == {"media_rails_ids": [10, 20]}


@pytest.mark.offline
def test_version_reconciliation_endpoints(client, dev_secret, monkeypatch):
    import app.endpoints.database as endpoint_db

    monkeypatch.setattr(app.state, "redis_conn", object(), raising=False)
    monkeypatch.setattr(endpoint_db, "get_media_versions", lambda: {10: "version-a"})
    monkeypatch.setattr(endpoint_db, "get_media_hierarchies",
                        lambda: {10: [1, 2, 3, 1, 2]})
    observed = []

    def invalidate(media_id, expected_version, redis_connection):
        observed.append((media_id, expected_version))
        return True

    monkeypatch.setattr(endpoint_db, "invalidate_media", invalidate)

    versions_token = create_api_token(dev_secret, "/lesson/versions")
    response = client.post(
        "/lesson/versions",
        headers={"Authorization": f"Bearer {versions_token}"},
    )
    assert response.status_code == 200
    assert response.json() == {
        "media_versions": {"10": "version-a"},
        "media_hierarchies": {"10": [1, 2, 3, 1, 2]},
    }

    path = "/lesson/media/10/invalidate"
    invalidate_token = create_api_token(dev_secret, path)
    response = client.post(
        path,
        json={"expected_video_version": "version-a"},
        headers={"Authorization": f"Bearer {invalidate_token}"},
    )
    assert response.status_code == 200
    assert response.json() == {"invalidated": True}
    assert observed == [(10, "version-a")]


@pytest.mark.offline
def test_hierarchy_sync_endpoint(client, dev_secret, monkeypatch):
    import app.endpoints.database as endpoint_db

    observed = []

    def sync(media_id, video_version, course_id, lecture_id, lesson_id):
        observed.append((media_id, video_version, course_id, lecture_id,
                         lesson_id))
        return True

    monkeypatch.setattr(endpoint_db, "sync_media_hierarchy", sync)
    path = "/lesson/media/10/hierarchy"
    token = create_api_token(dev_secret, path)
    response = client.post(path, json={
        "video_version": "version-a", "course_rails_id": 1,
        "lecture_rails_id": 2, "lesson_rails_id": 3,
    }, headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 200
    assert response.json() == {"updated": True}
    assert observed == [(10, "version-a", 1, 2, 3)]


@pytest.mark.offline
def test_key_rotation_dual_secrets(client, monkeypatch):
    import app.endpoints.database as endpoint_db

    monkeypatch.setattr(endpoint_db, "get_all_media_rails_ids", lambda: [42])

    new_secret = "new_secret_key_with_at_least_32_characters_1"
    old_secret = "old_secret_key_with_at_least_32_characters_2"

    settings = get_settings()
    monkeypatch.setattr(settings, "MAMPF_API_SECRET", f"{new_secret},{old_secret}")

    # Token signed with OLD secret
    old_token = create_api_token(old_secret, "/lesson/list")
    # Token signed with NEW secret
    new_token = create_api_token(new_secret, "/lesson/list")

    resp_old = client.post(
        "/lesson/list",
        headers={"Authorization": f"Bearer {old_token}"},
    )
    resp_new = client.post(
        "/lesson/list",
        headers={"Authorization": f"Bearer {new_token}"},
    )

    assert resp_old.status_code == 200
    assert resp_new.status_code == 200


@pytest.mark.offline
def test_public_health_and_ready_unsigned(client, monkeypatch):
    from app.services import health

    monkeypatch.setattr(health, "_check_database", lambda engine: {"ok": True})
    monkeypatch.setattr(health, "_check_redis", lambda conn: {"ok": True})
    monkeypatch.setattr(health, "_check_queue", lambda conn: {"ok": True})
    monkeypatch.setattr(health, "_check_embedder", lambda client: {"ok": True})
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


@pytest.mark.offline
def test_ingest_with_json_body_accepted(client, dev_secret):
    from contextlib import nullcontext
    from inspect import signature
    from unittest.mock import MagicMock
    from app.core import deps

    mock_queue = MagicMock()
    mock_job = MagicMock()
    mock_job.id = "test-job-123"
    mock_queue.enqueue.return_value = mock_job
    mock_queue.fetch_job.return_value = None
    mock_queue.connection.lock.return_value = nullcontext()

    app.dependency_overrides[deps.get_transcription_queue] = lambda: mock_queue

    try:
        token = create_api_token(dev_secret, "/lesson/ingest")
        payload = {
            "media_rails_id": 42,
            "course_rails_id": 10,
            "video_url": "http://example.com/video.mp4",
            "transcript_upload_url": "http://example.com/upload",
            "transcription_failed_url": "http://example.com/failed",
            "lecture_rails_id": 5,
            "lesson_rails_id": 7,
            "video_version": "test-version-hash",
        }

        response = client.post(
            "/lesson/ingest",
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200
        assert response.json() == {"status": "queued", "job_id": "test-job-123"}
        assert mock_queue.enqueue.called
        enqueue_args = mock_queue.enqueue.call_args[0]
        job_args = signature(enqueue_args[0]).bind(*enqueue_args[1:]).arguments
        assert job_args["video_version"] == "test-version-hash"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.offline
@pytest.mark.parametrize("video_version", [None, "../other", ""])
def test_ingest_requires_safe_video_version(client, dev_secret, video_version):
    from unittest.mock import MagicMock
    from app.core import deps

    app.dependency_overrides[deps.get_transcription_queue] = lambda: MagicMock()
    token = create_api_token(dev_secret, "/lesson/ingest")
    payload = {
        "media_rails_id": 42,
        "course_rails_id": 10,
        "video_url": "http://example.com/video.mp4",
        "transcript_upload_url": "http://example.com/upload",
    }
    if video_version is not None:
        payload["video_version"] = video_version

    try:
        response = client.post(
            "/lesson/ingest",
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 422
    finally:
        app.dependency_overrides.clear()
