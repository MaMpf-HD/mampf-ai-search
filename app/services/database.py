import logging
from typing import List, Optional, cast
from sqlmodel import create_engine, Session, select, delete, col
from sqlalchemy import select as sqlalchemy_select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import aliased
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel.sql.expression import Select
from redis import Redis
from redis.exceptions import RedisError

from app.core.config import get_settings
from app.core.exceptions import DatabaseError
from app.models.schemas import Lesson, Lecture, Course, ChunkDB, ChunkWithEmbedding, Media
from app.services.transcript_store import delete_transcript

settings = get_settings()
logger = logging.getLogger(__name__)

_database_engine: Engine | None = None

# Important to distinguish between postgres ids and rails ids for the models!
def get_database_engine() -> Engine:
    global _database_engine
    
    if _database_engine is None:
        _database_engine = create_engine(
            url=settings.DATABASE_URL,
            echo=False
        )
    
    return _database_engine

    
def insert_db(
    media_rails_id: int, 
    lecture_rails_id: Optional[int], 
    course_rails_id: int,
    vectors: List[ChunkWithEmbedding], 
    video_version: str,
    lesson_rails_id: Optional[int] = None,
):
    engine = get_database_engine()

    try:
        with Session(engine) as session:
            course = get_course_or_create(course_rails_id, session)
            assert course.id is not None
            lecture = get_lecture_or_create(lecture_rails_id, course.id, session) if lecture_rails_id is not None else None
            
            lesson = None
            if lesson_rails_id is not None and lecture is not None:
                assert lecture.id is not None
                lesson = get_lesson_or_create(lesson_rails_id, lecture.id, session)
            
            statement = select(Media).where(Media.rails_id == media_rails_id)
            existing_media = session.exec(statement).first()
            
            if existing_media:
                logger.warning(
                    f"Media with rails_id {media_rails_id} already exists. "
                    f"Clearing existing chunks and updating hierarchy to perform an idempotent overwrite."
                )
                media = existing_media
                media.video_version = video_version
                media.course_id = course.id
                media.lecture_id = lecture.id if lecture else None
                media.lesson_id = lesson.id if lesson else None
                session.add(media)
                
                assert media.id is not None
                delete_statement = delete(ChunkDB).where(col(ChunkDB.media_id) == media.id)
                session.exec(delete_statement)
                session.flush()
            else:
                logger.info(f"Creating fresh media record for rails_id {media_rails_id}.")
                media = create_media(media_rails_id, course.id, lecture.id if lecture else None, lesson.id if lesson else None, session)
                media.video_version = video_version
            
            insert_chunks(vectors, media, session)

    except SQLAlchemyError as e:
        raise DatabaseError(f"Database operation failed: {e}") from e

def create_media(media_rails_id: int, course_id: int, lecture_id: Optional[int], lesson_id: Optional[int], session: Session) -> Media:
    media = Media(rails_id=media_rails_id, name="", course_id=course_id, lecture_id=lecture_id, lesson_id=lesson_id)

    session.add(media)
    session.flush()
    session.refresh(media)

    return media

def get_lesson_or_create(lesson_rails_id: int, lecture_id: int, session: Session) -> Lesson:
    statement = select(Lesson).where(Lesson.rails_id == lesson_rails_id)
    lesson = session.exec(statement).first()
    if lesson:
        lesson.lecture_id = lecture_id
        session.add(lesson)
        return lesson
    
    lesson = Lesson(rails_id=lesson_rails_id, name="", lecture_id=lecture_id)
    session.add(lesson)
    session.flush()
    session.refresh(lesson)
    return lesson

def insert_chunks(chunks: List[ChunkWithEmbedding], media: Media, session: Session):
    assert media.id is not None
    db_chunks = []
    for chunk in chunks:
        chunk_db = ChunkDB(
            **chunk.model_dump(),
            media_id=media.id
        )
        db_chunks.append(chunk_db)

    session.add_all(db_chunks)
    session.commit()

def media_exists(media_rails_id: int, redis_connection: Redis) -> bool:
    cache_key = f"media_exists:{media_rails_id}"

    try:
        cached_value = redis_connection.get(cache_key)
        if cached_value is not None:
            logger.debug(f"Cache hit for media_exists with media_rails_id={media_rails_id}")
            return cached_value in (b"True", "True")

    except RedisError as e:
        logger.warning("Redis read error for %s: %s", cache_key, e)

    # Cache Miss
    engine = get_database_engine()
    logger.debug(f"Cache miss for media_exists with media_rails_id={media_rails_id}. Querying database.")
    
    try:
        with Session(engine) as session:
            statement = select(Media).where(Media.rails_id == media_rails_id)
            media = session.exec(statement).first()
            exists = bool(media)
            
            try:
                redis_connection.setex(cache_key, settings.LECTURE_EXISTS_TTL, str(exists))
            except RedisError as e:
                logger.warning("Redis write error for %s: %s", cache_key, e)
                
            return exists
            
    except SQLAlchemyError as e:
        raise DatabaseError(f"Database operation failed: {e}") from e

def get_all_media_rails_ids() -> List[int]:
    engine = get_database_engine()
    logger.debug("Querying all media rails IDs from database.")
    
    try:
        with Session(engine) as session:
            statement = select(Media.rails_id)
            rails_ids = list(session.exec(statement).all())
                
            return rails_ids
            
    except SQLAlchemyError as e:
        raise DatabaseError(f"Database operation failed: {e}") from e

def get_media_versions() -> dict[int, Optional[str]]:
    engine = get_database_engine()
    try:
        with Session(engine) as session:
            rows = session.exec(select(Media.rails_id, Media.video_version)).all()
            return {rails_id: version for rails_id, version in rows}
    except SQLAlchemyError as e:
        raise DatabaseError(f"Database operation failed: {e}") from e

# Returns {media_rails_id: [course_id, lecture_id, lesson_id,
#                           lecture_course_id, lesson_lecture_id]}.
def get_media_hierarchies() -> dict[int, list[Optional[int]]]:
    engine = get_database_engine()
    try:
        with Session(engine) as session:
            lecture_course = aliased(Course)
            lesson_lecture = aliased(Lecture)
            statement = cast(
                Select[tuple[int, int, int, int, int, int]],
                sqlalchemy_select(col(Media.rails_id), col(Course.rails_id),
                                  col(Lecture.rails_id), col(Lesson.rails_id),
                                  col(lecture_course.rails_id),
                                  col(lesson_lecture.rails_id))
                .join(Course, col(Media.course_id) == col(Course.id))
                .outerjoin(Lecture, col(Media.lecture_id) == col(Lecture.id))
                .outerjoin(Lesson, col(Media.lesson_id) == col(Lesson.id))
                .outerjoin(lecture_course,
                           col(Lecture.course_id) == col(lecture_course.id))
                .outerjoin(lesson_lecture,
                           col(Lesson.lecture_id) == col(lesson_lecture.id))
            )
            rows = session.exec(statement).all()
            return {row[0]: list(row[1:]) for row in rows}
    except SQLAlchemyError as e:
        raise DatabaseError(f"Failed to list media hierarchies: {e}") from e

def sync_media_hierarchy(media_rails_id: int, video_version: str,
                         course_rails_id: int, lecture_rails_id: Optional[int],
                         lesson_rails_id: Optional[int]) -> bool:
    engine = get_database_engine()
    try:
        with Session(engine) as session:
            media = session.exec(
                select(Media).where(Media.rails_id == media_rails_id)
                .with_for_update()
            ).first()
            if media is None or media.video_version != video_version:
                return False

            course = get_course_or_create(course_rails_id, session)
            assert course.id is not None
            lecture = (get_lecture_or_create(lecture_rails_id, course.id, session)
                       if lecture_rails_id is not None else None)
            lecture_id = lecture.id if lecture is not None else None
            if lecture is not None:
                assert lecture_id is not None
            lesson = (get_lesson_or_create(lesson_rails_id, lecture_id, session)
                      if lesson_rails_id is not None and lecture_id is not None else None)
            media.course_id = course.id
            media.lecture_id = lecture_id
            media.lesson_id = lesson.id if lesson else None
            session.add(media)
            session.commit()
            return True
    except SQLAlchemyError as e:
        raise DatabaseError(f"Failed to sync media hierarchy {media_rails_id}: {e}") from e

def invalidate_media(media_rails_id: int, expected_video_version: Optional[str],
                     redis_connection: Redis) -> bool:
    engine = get_database_engine()
    try:
        with Session(engine) as session:
            media = session.exec(
                select(Media).where(Media.rails_id == media_rails_id).with_for_update()
            ).first()
            if media is None or media.video_version != expected_video_version:
                return False
            assert media.id is not None
            session.exec(delete(ChunkDB).where(col(ChunkDB.media_id) == media.id))
            session.delete(media)
            session.commit()
    except SQLAlchemyError as e:
        raise DatabaseError(f"Failed to invalidate media {media_rails_id}: {e}") from e

    try:
        redis_connection.delete(f"media_exists:{media_rails_id}")
    except RedisError as e:
        logger.warning("Redis delete error for media %s: %s", media_rails_id, e)
    if expected_video_version is not None:
        delete_transcript(media_rails_id, expected_video_version)
    return True

def get_lecture_or_create(lecture_rails_id: int, course_id: int, session: Session) -> Lecture:
    
    statement = select(Lecture).where(Lecture.rails_id == lecture_rails_id)
    lecture = session.exec(statement).first()
    if lecture:
        lecture.course_id = course_id
        session.add(lecture)
        return lecture
    
    lecture = Lecture(rails_id=lecture_rails_id, name="", course_id=course_id)
    session.add(lecture)
    session.flush()
    session.refresh(lecture)
    return lecture

def get_course_or_create(course_rails_id: int, session: Session) -> Course:
    
    statement = select(Course).where(Course.rails_id == course_rails_id)
    course = session.exec(statement).first()
    if course:
        return course
    
    course = Course(rails_id=course_rails_id, name="")
    session.add(course)
    session.flush()
    session.refresh(course)
    return course


def delete_media(media_rails_id: int, redis_connection: Redis) -> bool:
    engine = get_database_engine()
    deleted = False

    try:
        with Session(engine) as session:
            statement = select(Media).where(Media.rails_id == media_rails_id)
            media = session.exec(statement).first()
            if media:
                assert media.id is not None
                delete_chunks_statement = delete(ChunkDB).where(col(ChunkDB.media_id) == media.id)
                session.exec(delete_chunks_statement)
                session.delete(media)
                session.commit()
                deleted = True
                logger.info(f"Deleted media record and chunks for rails_id {media_rails_id}.")
            else:
                logger.warning(f"Media with rails_id {media_rails_id} not found for deletion.")
    except SQLAlchemyError as e:
        raise DatabaseError(f"Failed to delete media {media_rails_id}: {e}") from e

    # Invalidate Redis cache
    cache_key = f"media_exists:{media_rails_id}"
    try:
        redis_connection.delete(cache_key)
    except RedisError as e:
        logger.warning("Redis delete error for %s: %s", cache_key, e)

    # Delete transcript store files
    delete_transcript(media_rails_id)

    return deleted
