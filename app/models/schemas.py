from pydantic import BaseModel
from typing import Optional
import uuid

class IngestRequest(BaseModel):
    lecture_id: str

class SearchRequest(BaseModel):
    query: str
    filters: Optional[dict] = None