import pytest
from unittest.mock import MagicMock
from app.models.schemas import Media
from app.services.database import insert_db


@pytest.mark.offline
@pytest.mark.parametrize("cached_value", [b"True", "True", b"False", "False"])
def test_media_exists_accepts_bytes_and_text_cache_values(cached_value):
    from app.services.database import media_exists

    redis = MagicMock()
    redis.get.return_value = cached_value

    assert media_exists(42, redis) is (cached_value in (b"True", "True"))


@pytest.mark.offline
def test_sync_media_hierarchy_updates_existing_index_without_chunks(monkeypatch):
    from app.services import database as db_service

    mock_session = MagicMock()
    mock_context = MagicMock()
    mock_context.__enter__.return_value = mock_session
    monkeypatch.setattr(db_service, "get_database_engine", lambda: object())
    monkeypatch.setattr(db_service, "Session", lambda engine: mock_context)

    media = Media(rails_id=42, name="", video_version="version-a",
                  course_id=1, lecture_id=2, lesson_id=3)
    mock_session.exec.return_value.first.return_value = media
    course = MagicMock(id=5)
    lecture = MagicMock(id=6)
    lesson = MagicMock(id=7)
    monkeypatch.setattr(db_service, "get_course_or_create", lambda *_: course)
    monkeypatch.setattr(db_service, "get_lecture_or_create", lambda *_: lecture)
    monkeypatch.setattr(db_service, "get_lesson_or_create", lambda *_: lesson)

    assert db_service.sync_media_hierarchy(42, "version-a", 50, 60, 70)
    assert (media.course_id, media.lecture_id, media.lesson_id) == (5, 6, 7)
    mock_session.commit.assert_called_once()

    mock_session.reset_mock()
    assert not db_service.sync_media_hierarchy(42, "other-version", 50, 60, 70)
    mock_session.commit.assert_not_called()


@pytest.mark.offline
def test_existing_parent_links_follow_hierarchy_changes():
    from app.services.database import get_lecture_or_create, get_lesson_or_create

    session = MagicMock()
    lecture = MagicMock(course_id=1)
    lesson = MagicMock(lecture_id=2)
    session.exec.return_value.first.side_effect = [lecture, lesson]

    assert get_lecture_or_create(10, 5, session) is lecture
    assert get_lesson_or_create(20, 6, session) is lesson
    assert lecture.course_id == 5
    assert lesson.lecture_id == 6


@pytest.mark.offline
def test_get_media_hierarchies_includes_parent_links(monkeypatch):
    from app.services import database as db_service

    session = MagicMock()
    session.exec.return_value.all.return_value = [
        (42, 1, 2, 3, 1, 2),
    ]
    context = MagicMock()
    context.__enter__.return_value = session
    monkeypatch.setattr(db_service, "get_database_engine", lambda: object())
    monkeypatch.setattr(db_service, "Session", lambda engine: context)

    assert db_service.get_media_hierarchies() == {42: [1, 2, 3, 1, 2]}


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
