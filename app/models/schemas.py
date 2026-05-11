from pydantic import BaseModel
from typing import Optional, TypedDict

class IngestRequest(BaseModel):
    lecture_id: str

class SearchRequest(BaseModel):
    query: str
    filters: Optional[dict] = None

# From https://github.com/m-bain/whisperX/blob/main/whisperx/schema.py#L73
# Only used for type hinting.
class SingleWordSegment(TypedDict):
    """
    A single word of a speech.
    """
    word: str
    start: float
    end: float
    score: float

class Chunk(TypedDict):
    text: str
    start: float
    end: float
    index: int
    
class ChunkWithEmbedding(Chunk):
    vector: list[float]