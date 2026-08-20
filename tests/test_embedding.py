import json
import pytest
from app.core.config import get_settings
from app.models.schemas import Chunk
from app.services.embedding import embed_lesson
from tests.conftest import EMBEDDING_CACHE

settings = get_settings()


@pytest.mark.real
def test_embed_lesson(require_embedder):
    chunks = [
        Chunk(index=0, text="Dies ist der erste Testchunk über Lineare Algebra.", start=0.0, end=5.0, language="de", word_segments=[]),
        Chunk(index=1, text="Dies ist der zweite Testchunk über Vektorräume und Basen.", start=5.0, end=10.0, language="de", word_segments=[]),
    ]

    embedded_chunks = embed_lesson(chunks)

    assert len(embedded_chunks) == len(chunks)
    assert len(embedded_chunks[0].vector) == settings.EMBEDDING_DIM
    assert isinstance(embedded_chunks[0].vector[0], float)
    assert any(x != 0.0 for x in embedded_chunks[0].vector)

    EMBEDDING_CACHE.parent.mkdir(parents=True, exist_ok=True)
    with open(EMBEDDING_CACHE, "w", encoding="utf-8") as f:
        json.dump([chunk.model_dump() for chunk in embedded_chunks], f, indent=4)
