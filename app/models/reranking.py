"""Contract between the reranker server and its client.

Pydantic only: the model host's venv has no database packages, so this module
must not import app.models.schemas.
"""

from typing import Annotated

from pydantic import BaseModel, Field

Sentence = Annotated[str, Field(max_length=2000)]
Chunk = Annotated[list[Sentence], Field(min_length=1, max_length=200)]


class RerankRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    # Each chunk as its sentences, split as in training (ftcore's splitter).
    chunks: list[Chunk] = Field(min_length=1, max_length=100)


class RerankedChunk(BaseModel):
    # Orders the chunks of one query. Not calibrated across queries.
    score: float
    # One per sentence of the chunk. None if truncation cut off all its tokens.
    keep: list[float | None]


class RerankResponse(BaseModel):
    # In the order of the request's chunks.
    results: list[RerankedChunk]
