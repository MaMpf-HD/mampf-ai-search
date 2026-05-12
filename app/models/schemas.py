from __future__ import annotations

from typing import Optional, List, TypedDict, TYPE_CHECKING
from pydantic import BaseModel

if TYPE_CHECKING:
    from whisperx.schema import SingleWordSegment

class IngestRequest(BaseModel):
    lecture_id: str

class SearchRequest(BaseModel):
    query: str
    filters: Optional[dict] = None

class Chunk(TypedDict):
    text: str
    start: float
    end: float
    index: int
    word_segments: List[SingleWordSegment]
    
class ChunkWithEmbedding(Chunk):
    vector: list[float]