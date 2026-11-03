import pytest
from unittest.mock import MagicMock
from fastapi.testclient import TestClient

from app.main import app
from app.core.config import get_settings
from app.core.security import create_api_token
from app.core.deps import get_redis_connection
from app.models.schemas import SingleWordSegmentSchema
from app.services.transcript_store import save_transcript, load_transcript, delete_transcript
from app.services.database import delete_media, invalidate_media


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def dev_secret():
    return get_settings().MAMPF_API_SECRET


def _sample_words() -> list[SingleWordSegmentSchema]:
    return [
        {"word": "test", "start": 0.0, "end": 1.0, "score": 1.0}
    ]


@pytest.mark.offline
def test_delete_transcript(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "TRANSCRIPT_STORE_DIR", str(tmp_path))
    media_id = 99999

    words = _sample_words()
    version = "v1"
    save_transcript(media_id, words, "en", "WEBVTT\n\n00:00.000 --> 00:01.000\ntest\n", video_version=version)
    save_transcript(media_id, words, "en", "WEBVTT\n\n00:00.000 --> 00:01.000\ntest\n", video_version="v2")

    assert load_transcript(media_id, video_version=version) is not None
    assert delete_transcript(media_id) is True
    assert load_transcript(media_id, video_version=version) is None
    assert load_transcript(media_id, video_version="v2") is None
    assert delete_transcript(media_id) is False


@pytest.mark.offline
def test_delete_media_service_with_mocks(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "TRANSCRIPT_STORE_DIR", str(tmp_path))

    media_rails_id = 12345

    # Mock Session and Engine
    mock_media = MagicMock()
    mock_media.id = 100
    mock_media.rails_id = media_rails_id

    mock_session = MagicMock()
    mock_session.exec.return_value.first.return_value = mock_media

    mock_engine = MagicMock()
    mock_session_ctx = MagicMock()
    mock_session_ctx.__enter__.return_value = mock_session
    mock_session_ctx.__exit__.return_value = None

    from app.services import database as db_service
    monkeypatch.setattr(db_service, "get_database_engine", lambda: mock_engine)
    monkeypatch.setattr(db_service, "Session", lambda engine: mock_session_ctx)

    # Save dummy transcript to verify cleanup
    words = _sample_words()
    save_transcript(media_rails_id, words, "en", "WEBVTT\n\n00:00.000 --> 00:01.000\ntest\n", video_version="v1")
    assert load_transcript(media_rails_id, video_version="v1") is not None

    mock_redis = MagicMock()

    # Perform delete
    deleted = delete_media(media_rails_id, redis_connection=mock_redis)
    assert deleted is True

    # Verify session deleted chunks and media
    assert mock_session.exec.call_count >= 1
    mock_session.delete.assert_called_once_with(mock_media)
    mock_session.commit.assert_called_once()

    # Verify Redis cache invalidated
    mock_redis.delete.assert_called_once_with(f"media_exists:{media_rails_id}")

    # Verify transcript store files deleted
    assert load_transcript(media_rails_id, video_version="v1") is None


@pytest.mark.offline
def test_invalidate_media_only_deletes_observed_version(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "TRANSCRIPT_STORE_DIR", str(tmp_path))
    from app.services import database as db_service

    media = MagicMock(id=100, rails_id=12345, video_version="new-version")
    session = MagicMock()
    session.exec.return_value.first.return_value = media
    context = MagicMock()
    context.__enter__.return_value = session
    monkeypatch.setattr(db_service, "get_database_engine", MagicMock())
    monkeypatch.setattr(db_service, "Session", lambda engine: context)
    redis = MagicMock()

    assert invalidate_media(12345, "old-version", redis) is False
    session.delete.assert_not_called()
    redis.delete.assert_not_called()

    media.video_version = "old-version"
    assert invalidate_media(12345, "old-version", redis) is True
    session.delete.assert_called_once_with(media)
    session.commit.assert_called_once()
    redis.delete.assert_called_once_with("media_exists:12345")


@pytest.mark.offline
def test_delete_media_not_found(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "TRANSCRIPT_STORE_DIR", str(tmp_path))

    mock_session = MagicMock()
    mock_session.exec.return_value.first.return_value = None

    mock_engine = MagicMock()
    mock_session_ctx = MagicMock()
    mock_session_ctx.__enter__.return_value = mock_session
    mock_session_ctx.__exit__.return_value = None

    from app.services import database as db_service
    monkeypatch.setattr(db_service, "get_database_engine", lambda: mock_engine)
    monkeypatch.setattr(db_service, "Session", lambda engine: mock_session_ctx)

    mock_redis = MagicMock()
    deleted = delete_media(99999, redis_connection=mock_redis)
    assert deleted is False


@pytest.mark.offline
def test_delete_media_endpoint_auth_and_response(client, dev_secret, monkeypatch):
    import app.endpoints.database as endpoint_db

    media_rails_id = 42

    # Test without auth token -> 401
    resp_unauth = client.delete(f"/lesson/media/{media_rails_id}")
    assert resp_unauth.status_code == 401

    # Test with wrong scope token -> 401
    wrong_scope_token = create_api_token(dev_secret, "/lesson/search")
    resp_wrong_scope = client.delete(
        f"/lesson/media/{media_rails_id}",
        headers={"Authorization": f"Bearer {wrong_scope_token}"}
    )
    assert resp_wrong_scope.status_code == 401

    # Mock delete_media in endpoint
    monkeypatch.setattr(endpoint_db, "delete_media", lambda m_id, redis_connection=None: True)
    app.dependency_overrides[get_redis_connection] = lambda: MagicMock()

    valid_token = create_api_token(dev_secret, f"/lesson/media/{media_rails_id}")
    try:
        resp_valid = client.delete(
            f"/lesson/media/{media_rails_id}",
            headers={"Authorization": f"Bearer {valid_token}"}
        )
    finally:
        app.dependency_overrides.clear()

    assert resp_valid.status_code == 200
    assert resp_valid.json() == {
        "status": "deleted",
        "media_rails_id": media_rails_id,
        "found": True
    }
