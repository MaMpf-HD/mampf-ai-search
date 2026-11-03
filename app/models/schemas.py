from app.core.config import get_settings
from typing import Optional, List
from typing_extensions import TypedDict # for python < 3.12, otherwise can be imported from typing
from pydantic import BaseModel, Field as PydanticField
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

class IngestMediaRequest(BaseModel):
    media_rails_id: int
    course_rails_id: int
    video_url: str
    transcript_upload_url: str
    transcription_failed_url: Optional[str] = None
    lecture_rails_id: Optional[int] = None
    lesson_rails_id: Optional[int] = None
    # Uniquely identifies this recording for transcript cache invalidation.
    video_version: str = PydanticField(pattern=r"^[A-Za-z0-9_-]+$")

class InvalidateMediaRequest(BaseModel):
    expected_video_version: Optional[str] = None

class SyncMediaHierarchyRequest(BaseModel):
    video_version: str = PydanticField(pattern=r"^[A-Za-z0-9_-]+$")
    course_rails_id: int
    lecture_rails_id: Optional[int] = None
    lesson_rails_id: Optional[int] = None

class TranscriptStoreData(BaseModel):
    word_segments: List[SingleWordSegmentSchema]
    language: str
    video_version: str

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

class Media(SQLModel, table=True):
    __tablename__ = "media"
    id: Optional[int] = Field(default=None, primary_key=True)
    rails_id: int = Field(unique=True, index=True)
    video_version: Optional[str] = None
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
