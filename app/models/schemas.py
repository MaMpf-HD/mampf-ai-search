from __future__ import annotations

from typing import Optional, List
from typing_extensions import TypedDict # for python < 3.12, otherwise can be imported from typing
from pydantic import BaseModel
    
class SingleWordSegmentSchema(TypedDict):
    """
    Mirror of whisperx SingleWordSegment.
    So that we can use it without importing whisperx (sadly using TYPE_CHECKING does not work in that case)
    """
    word: str
    start: float
    end: float
    score: float

class IngestRequest(BaseModel):
    lecture_id: str

class SearchRequest(BaseModel):
    query: str
    filters: Optional[dict] = None

class Chunk(BaseModel):
    text: str
    start: float
    end: float
    index: int
    language: str
    word_segments: List[SingleWordSegmentSchema] = None
    
class ChunkWithEmbedding(Chunk):
    vector: list[float]