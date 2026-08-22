import logging
from typing import List, Optional
from fastapi import Depends
from sqlmodel import create_engine, Session, select, delete
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from redis import Redis
from redis.exceptions import RedisError

from app.core.config import get_settings
from app.core.exceptions import DatabaseError
from app.models.schemas import Lesson, Lecture, Course, ChunkDB, ChunkWithEmbedding, Media

settings = get_settings()
logger = logging.getLogger(__name__)

_database_engine : Engine = None

# Important to distinguish between postgres ids and rails ids for the models!
def get_database_engine() -> Engine:
    global _database_engine
    
    if _database_engine is None:
        _database_engine = create_engine(
            url=settings.DATABASE_URL,
            echo=True
        )
    
    return _database_engine

    
def insert_db(
    media_rails_id: int, 
    lecture_rails_id: Optional[int], 
    course_rails_id: int,
    vectors: List[ChunkWithEmbedding], 
    lesson_rails_id: Optional[int] = None
):
    engine = get_database_engine()

    try:
        with Session(engine) as session:
            course = get_course_or_create(course_rails_id, session)
            lecture = get_lecture_or_create(lecture_rails_id, course.id, session) if lecture_rails_id is not None else None
            
            lesson = None
            if lesson_rails_id is not None and lecture is not None:
                lesson = get_lesson_or_create(lesson_rails_id, lecture.id, session)
            
            statement = select(Media).where(Media.rails_id == media_rails_id)
            existing_media = session.exec(statement).first()
            
            if existing_media:
                logger.warning(
                    f"Media with rails_id {media_rails_id} already exists. "
                    f"Clearing existing chunks and updating hierarchy to perform an idempotent overwrite."
                )
                media = existing_media
                media.course_id = course.id
                media.lecture_id = lecture.id if lecture else None
                media.lesson_id = lesson.id if lesson else None
                session.add(media)
                
                delete_statement = delete(ChunkDB).where(ChunkDB.media_id == media.id)
                session.exec(delete_statement)
                session.flush()
            else:
                logger.info(f"Creating fresh media record for rails_id {media_rails_id}.")
                media = create_media(media_rails_id, course.id, lecture.id if lecture else None, lesson.id if lesson else None, session)
            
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
        return lesson
    
    lesson = Lesson(rails_id=lesson_rails_id, name="", lecture_id=lecture_id)
    session.add(lesson)
    session.flush()
    session.refresh(lesson)
    return lesson

def insert_chunks(chunks: List[ChunkWithEmbedding], media: Media, session: Session):
    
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
            return cached_value.decode("utf-8") == "True"

    except RedisError as e:
        logger.exception(f"Redis read error: {e}")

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
                logger.exception(f"Redis write error: {e}")
                
            return exists
            
    except SQLAlchemyError as e:
        raise DatabaseError(f"Database operation failed: {e}") from e

def get_all_media_rails_ids() -> List[int]:
    engine = get_database_engine()
    logger.debug("Cache miss for all_media_rails_ids. Querying database.")
    
    try:
        with Session(engine) as session:
            statement = select(Media.rails_id)
            rails_ids = list(session.exec(statement).all())
                
            return rails_ids
            
    except SQLAlchemyError as e:
        raise DatabaseError(f"Database operation failed: {e}") from e

def get_lecture_or_create(lecture_rails_id: int, course_id: int, session: Session) -> Lecture:
    
    statement = select(Lecture).where(Lecture.rails_id == lecture_rails_id)
    lecture = session.exec(statement).first()
    if lecture:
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

def get_chunks(chunk_ids: int | List[int]) -> List[ChunkDB]:

    if isinstance(chunk_ids, int):
        chunk_ids = [chunk_ids]
        
    if not chunk_ids:
        return []

    engine = get_database_engine()

    try:
        with Session(engine) as session:
            statement = select(ChunkDB).where(ChunkDB.id.in_(chunk_ids))
            chunks = session.exec(statement).all()
        
    except SQLAlchemyError as e:
        raise DatabaseError(f"Failed to get chunks: {e}") from e
    
    id_set = set(chunk_ids)
    found_ids = {chunk.id for chunk in chunks}
    
    missing_ids = id_set - found_ids
    
    if missing_ids:
        logger.warning(f"Could not find the following chunk IDs in the database: {missing_ids}")
    
    return list(chunks)


def delete_media(media_rails_id: int, redis_connection: Redis) -> bool:
    engine = get_database_engine()
    deleted = False

    try:
        with Session(engine) as session:
            statement = select(Media).where(Media.rails_id == media_rails_id)
            media = session.exec(statement).first()
            if media:
                delete_chunks_statement = delete(ChunkDB).where(ChunkDB.media_id == media.id)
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
    try:
        cache_key = f"media_exists:{media_rails_id}"
        redis_connection.delete(cache_key)
    except RedisError as e:
        logger.exception(f"Redis delete error for {cache_key}: {e}")

    # Delete transcript store files
    from app.services.transcript_store import delete_transcript
    delete_transcript(media_rails_id)

    return deleted