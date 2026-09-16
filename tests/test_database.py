import pytest
from unittest.mock import MagicMock
from app.models.schemas import Media
from app.services.database import insert_db


@pytest.mark.offline
def test_insert_db_updates_hierarchy_on_reingest(monkeypatch):
    """Verify that re-ingesting an existing medium updates its course_id, lecture_id, and lesson_id."""
    mock_engine = MagicMock()
    mock_session = MagicMock()
    mock_session_ctx = MagicMock()
    mock_session_ctx.__enter__.return_value = mock_session
    mock_session_ctx.__exit__.return_value = None

    from app.services import database as db_service
    monkeypatch.setattr(db_service, "get_database_engine", lambda: mock_engine)
    monkeypatch.setattr(db_service, "Session", lambda engine: mock_session_ctx)

    # Mock Course, Lecture, Lesson creation/retrieval
    mock_course = MagicMock()
    mock_course.id = 5
    mock_lecture = MagicMock()
    mock_lecture.id = 15
    mock_lesson = MagicMock()
    mock_lesson.id = 25

    monkeypatch.setattr(db_service, "get_course_or_create", lambda cid, s: mock_course)
    monkeypatch.setattr(db_service, "get_lecture_or_create", lambda lid, cid, s: mock_lecture)
    monkeypatch.setattr(db_service, "get_lesson_or_create", lambda lid, leid, s: mock_lesson)
    monkeypatch.setattr(db_service, "insert_chunks", lambda chunks, media, s: None)

    # Simulate existing media associated with old hierarchy
    existing_media = Media(
        id=1,
        rails_id=42,
        name="Old Name",
        course_id=1,
        lecture_id=2,
        lesson_id=3,
    )
    mock_session.exec.return_value.first.return_value = existing_media

    # Re-ingest medium with new lecture (15) and lesson (25)
    insert_db(
        media_rails_id=42,
        lecture_rails_id=1500,
        course_rails_id=500,
        vectors=[],
        video_version="new-version",
        lesson_rails_id=2500,
    )

    # Verify existing_media was updated
    assert existing_media.course_id == mock_course.id
    assert existing_media.lecture_id == mock_lecture.id
    assert existing_media.lesson_id == mock_lesson.id
    assert existing_media.video_version == "new-version"
    mock_session.add.assert_called_with(existing_media)
    mock_session.flush.assert_called()
