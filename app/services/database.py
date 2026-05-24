from __future__ import annotations

from typing import List, TYPE_CHECKING
from sqlmodel import create_engine, Session, select
from sqlalchemy.base import Engine

from app.core.config import settings
from app.models.schemas import Lecture, Course, ChunkDB, ChunkWithEmbedding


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

def insert_db(lecture_rails_id: int, course_rails_id: int, vectors: List[ChunkWithEmbedding]):
    engine = get_database_engine()

    with Session(engine) as session:

        course = get_course_or_create(course_rails_id, session)

        lecture = get_lecture_or_create(lecture_rails_id, course.id, session)
        
        insert_chunks(vectors, lecture, session)
        

def insert_chunks(chunks: List[ChunkWithEmbedding], lecture: Lecture, session: Session):
    
    db_chunks = []
    for chunk in chunks:
        chunk_db = ChunkDB(
            **chunk.model_dump(),
            lecture_id=lecture.id
        )
        db_chunks.append(chunk_db)

    session.add_all(db_chunks)
    session.commit()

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

def get_course_or_create(course_rails_id: int, session: Session) -> Lecture:
    
    statement = select(Course).where(Course.rails_id == course_rails_id)
    course = session.exec(statement).first()
    if course:
        return course
    
    course = Lecture(rails_id=course_rails_id, name="")
    session.add(course)
    session.flush()
    session.refresh(course)
    return course