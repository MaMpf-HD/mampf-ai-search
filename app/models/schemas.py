import json

from app.core.config import get_settings
from typing import Optional, List
from typing_extensions import TypedDict # for python < 3.12, otherwise can be imported from typing
from pydantic import BaseModel
from sqlmodel import Field, SQLModel, Relationship, Column, Computed
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from pgvector.sqlalchemy import Vector

settings = get_settings()
    
class SingleWordSegmentSchema(TypedDict):
    """
    Mirror of whisperx SingleWordSegment.
    So that we can use it without importing whisperx (sadly using TYPE_CHECKING does not work in that case, because pydantic needs to validate it.)
    """
    word: str
    start: float
    end: float
    score: float

class TranscriptStoreData(BaseModel):
    word_segments: List[SingleWordSegmentSchema]
    language: str

class IngestRequest(BaseModel):
    media_id: str

class SearchFilters(BaseModel):
    whitelist_lecture_ids: Optional[List[int]] = None
    whitelist_lesson_ids: Optional[List[int]] = None
    whitelist_media_ids: Optional[List[int]] = None
    exclude_media_ids: Optional[List[int]] = None

    def __str__(self) -> str:
            return json.dumps(self.model_dump(), indent=2)

class SearchRequest(BaseModel):
    query: str
    filters: SearchFilters

class Chunk(SQLModel):
    text: str
    start: float
    end: float
    index: int
    language: str
    word_segments: List[SingleWordSegmentSchema] = Field(sa_column=Column(JSONB))

class ChunkWithEmbedding(Chunk):
    vector: list[float] = Field(sa_column=Column(Vector(settings.EMBEDDING_DIM)))
    
class ChunkDB(ChunkWithEmbedding, table=True):
    __tablename__ = "chunks"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    media_id: int = Field(foreign_key="media.id")
    
    text_searchable: Optional[str] = Field(
        default=None,
        sa_column=Column(
            TSVECTOR,
             # make_tsvector is a custom function declared in the infrastructure_setup migration to pass variable to computed field which normally has to be immutable.
            Computed("make_tsvector(language, text)", persisted=True)
        )
    )
    
    media: Optional["Media"] = Relationship(back_populates="chunks")

class ChunkSearchResult(BaseModel):
    chunk_id: int
    media_rails_id: int
    start_time: float
    end_time: float
    chunk_index: int
    text: str
    rrf_score: float
    rerank_score: Optional[float] = None

class SentenceMatch(BaseModel):
    sentence: str
    start: float
    end: float
    # measures relevance to query
    rerank_score: Optional[float] = None

class ChunkSentenceScores(BaseModel):
    sentences: List[SentenceMatch]
    
# TODO: Maybe rename to MediaDB, LessonDB, LectureDB and have Media, Lesson and Lecture as datamodels with name, rails_id and so on. 
# Datamodels are then parsed from the request and given to the insert_db function which then creates the MediaDB, LessonDB and LectureDB models for the actual database insertion.
class Media(SQLModel, table=True):
    __tablename__ = "media"
    id: Optional[int] = Field(default=None, primary_key=True)
    rails_id: int = Field(unique=True, index=True)
    name: str
    chunks: List[ChunkDB] = Relationship(back_populates="media")
    lesson_id: Optional[int] = Field(default=None, foreign_key="lessons.id")
    lesson: Optional["Lesson"] = Relationship(back_populates="media")
    lecture_id: Optional[int] = Field(default=None, foreign_key="lectures.id")
    lecture: Optional["Lecture"] = Relationship(back_populates="media")
    course_id: Optional[int] = Field(default=None, foreign_key="courses.id")
    course: Optional["Course"] = Relationship(back_populates="media")

class Lesson(SQLModel, table=True):
    __tablename__ = "lessons"
    id: Optional[int] = Field(default=None, primary_key=True)
    rails_id: int = Field(unique=True, index=True)
    name: str
    media: List[Media] = Relationship(back_populates="lesson")
    lecture_id: Optional[int] = Field(foreign_key="lectures.id")
    lecture: Optional["Lecture"] = Relationship(back_populates="lessons")

class Lecture(SQLModel, table=True):
    __tablename__ = "lectures"
    id: Optional[int] = Field(default=None, primary_key=True)
    rails_id: int = Field(unique=True, index=True)
    name: str
    description: Optional[str] = None
    lessons: List[Lesson] = Relationship(back_populates="lecture")
    media: List[Media] = Relationship(back_populates="lecture")
    course_id: Optional[int] = Field(foreign_key="courses.id")
    course: Optional["Course"] = Relationship(back_populates="lectures")

class Course(SQLModel, table=True):
    __tablename__ = "courses"
    id: Optional[int] = Field(default=None, primary_key=True)
    rails_id: int = Field(unique=True, index=True)
    name: str
    description: Optional[str] = None
    lectures: List[Lecture] = Relationship(back_populates="course")
    media: List[Media] = Relationship(back_populates="course")