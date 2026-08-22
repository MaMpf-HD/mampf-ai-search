import pytest
from unittest.mock import MagicMock, patch
from sqlalchemy import select
from sqlmodel import Session

from app.models.schemas import SearchFilters, ChunkDB, Media, Lecture, Lesson, ChunkWithEmbedding
from app.services.search import _apply_db_filters, hybrid_search
from app.services.database import insert_db


@pytest.mark.offline
def test_search_blocked_when_all_whitelists_none():
    """Verify that hybrid_search returns [] immediately if no whitelists are provided."""
    session = MagicMock(spec=Session)
    filters = SearchFilters(
        whitelist_lecture_ids=None,
        whitelist_lesson_ids=None,
        whitelist_media_ids=None,
    )
    results = hybrid_search(
        session=session,
        query_text="linear algebra",
        filters=filters,
        top_k=10,
        rrf_k=60,
        reranking=False,
    )
    assert results == []
    session.exec.assert_not_called()


@pytest.mark.offline
@pytest.mark.parametrize(
    "empty_filters",
    [
        SearchFilters(whitelist_lecture_ids=[]),
        SearchFilters(whitelist_lesson_ids=[]),
        SearchFilters(whitelist_media_ids=[]),
        SearchFilters(whitelist_lecture_ids=[1], whitelist_media_ids=[]),
        SearchFilters(whitelist_lecture_ids=[], whitelist_media_ids=[10]),
    ],
)
def test_search_returns_empty_on_explicit_empty_whitelist(empty_filters):
    """Verify that if any provided whitelist is explicitly empty ([]), search returns [] immediately."""
    session = MagicMock(spec=Session)
    results = hybrid_search(
        session=session,
        query_text="eigenvalues",
        filters=empty_filters,
        top_k=10,
        rrf_k=60,
        reranking=False,
    )
    assert results == []
    session.exec.assert_not_called()


@pytest.mark.offline
def test_apply_db_filters_lecture_and_media_intersection():
    """Verify that _apply_db_filters creates an AND intersection across lecture and media whitelists."""
    filters = SearchFilters(
        whitelist_lecture_ids=[10, 20],
        whitelist_media_ids=[100, 200],
        exclude_media_ids=[999],
    )
    base_query = select(ChunkDB.id)
    filtered_query = _apply_db_filters(base_query, filters)
    compiled_sql = str(filtered_query.compile(compile_kwargs={"literal_binds": True}))

    # Must contain join with Media and Lecture
    assert "JOIN media" in compiled_sql
    assert "LEFT OUTER JOIN lectures" in compiled_sql or "JOIN lectures" in compiled_sql

    # Must contain IN clauses for both whitelist_lecture_ids AND whitelist_media_ids
    assert "lectures.rails_id IN (10, 20)" in compiled_sql
    assert "media.rails_id IN (100, 200)" in compiled_sql

    # Must contain NOT IN clause for exclude_media_ids
    assert "media.rails_id NOT IN (999)" in compiled_sql

    # Must connect conditions with AND (not OR)
    assert " AND " in compiled_sql


@pytest.mark.offline
def test_apply_db_filters_empty_whitelist_injects_false():
    """Verify that _apply_db_filters injects a false condition if an empty list is processed."""
    filters = SearchFilters(
        whitelist_media_ids=[],
    )
    base_query = select(ChunkDB.id)
    filtered_query = _apply_db_filters(base_query, filters)
    compiled_sql = str(filtered_query.compile(compile_kwargs={"literal_binds": True}))

    assert "false" in compiled_sql.lower() or "0 = 1" in compiled_sql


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
        lesson_rails_id=2500,
    )

    # Verify existing_media was updated
    assert existing_media.course_id == mock_course.id
    assert existing_media.lecture_id == mock_lecture.id
    assert existing_media.lesson_id == mock_lesson.id
    mock_session.add.assert_called_with(existing_media)
    mock_session.flush.assert_called()
