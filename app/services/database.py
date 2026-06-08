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
from app.models.schemas import Lesson, Lecture, Course, ChunkDB, ChunkWithEmbedding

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
    lesson_rails_id: int, 
    lecture_rails_id: int, 
    course_rails_id: int,
    vectors: List[ChunkWithEmbedding], 
):
    engine = get_database_engine()

    try:
        with Session(engine) as session:
            course = get_course_or_create(course_rails_id, session)
            lecture = get_lecture_or_create(lecture_rails_id, course.id, session)
            
            statement = select(Lesson).where(Lesson.rails_id == lesson_rails_id)
            existing_lesson = session.exec(statement).first()
            
            if existing_lesson:
                logger.warning(
                    f"Lesson with rails_id {lesson_rails_id} already exists. "
                    f"Clearing existing chunks to perform an idempotent overwrite."
                )
                lesson = existing_lesson
                
                delete_statement = delete(ChunkDB).where(ChunkDB.lesson_id == lesson.id)
                session.exec(delete_statement)
                session.flush()
            else:
                logger.info(f"Creating fresh lesson record for rails_id {lesson_rails_id}.")
                lesson = create_lesson(lesson_rails_id, lecture.id, session)
            
            insert_chunks(vectors, lesson, session)

    except SQLAlchemyError as e:
        raise DatabaseError(f"Database operation failed: {e}") from e

def create_lesson(lesson_rails_id: int, lecture_id: int, session: Session) -> Lesson:
    lesson = Lesson(rails_id=lesson_rails_id, name="", lecture_id=lecture_id)

    session.add(lesson)
    session.flush()
    session.refresh(lesson)

    return lesson

def insert_chunks(chunks: List[ChunkWithEmbedding], lesson: Lesson, session: Session):
    
    db_chunks = []
    for chunk in chunks:
        chunk_db = ChunkDB(
            **chunk.model_dump(),
            lesson_id=lesson.id
        )
        db_chunks.append(chunk_db)

    session.add_all(db_chunks)
    session.commit()

def lesson_exists(lesson_rails_id: int, redis_connection: Redis) -> bool:
    cache_key = f"lesson_exists:{lesson_rails_id}"

    try:
        cached_value = redis_connection.get(cache_key)
        if cached_value is not None:
            logger.debug(f"Cache hit for lesson_exists with lesson_rails_id={lesson_rails_id}")
            return cached_value.decode("utf-8") == "True"

    except RedisError as e:
        logger.exception(f"Redis read error: {e}")

    # Cache Miss
    engine = get_database_engine()
    logger.debug(f"Cache miss for lesson_exists with lesson_rails_id={lesson_rails_id}. Querying database.")
    
    try:
        with Session(engine) as session:
            statement = select(Lesson).where(Lesson.rails_id == lesson_rails_id)
            lesson = session.exec(statement).first()
            exists = bool(lesson)
            
            try:
                redis_connection.setex(cache_key, settings.LECTURE_EXISTS_TTL, str(exists))
            except RedisError as e:
                logger.exception(f"Redis write error: {e}")
                
            return exists
            
    except SQLAlchemyError as e:
        raise DatabaseError(f"Database operation failed: {e}") from e

def get_all_lesson_rails_ids() -> List[int]:
    engine = get_database_engine()
    logger.debug("Cache miss for all_lesson_rails_ids. Querying database.")
    
    try:
        with Session(engine) as session:
            statement = select(Lesson.rails_id)
            rails_ids = list(session.exec(statement).all())
                
            return rails_ids
            
    except SQLAlchemyError as e:
        raise DatabaseError(f"Database operation failed: {e}") from e

def get_lecture_or_create(lecture_rails_id: int, course_id: int, session: Session) -> Lesson:
    
    statement = select(Lecture).where(Lecture.rails_id == lecture_rails_id)
    lecture = session.exec(statement).first()
    if lecture:
        return lecture
    
    lecture = Lecture(rails_id=lecture_rails_id, name="", course_id=course_id)
    session.add(lecture)
    session.flush()
    session.refresh(lecture)
    return lecture

def get_course_or_create(course_rails_id: int, session: Session) -> Lesson:
    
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