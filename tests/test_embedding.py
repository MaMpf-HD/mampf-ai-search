import os
import json
import pytest
from app.core.config import get_settings
from app.services.chunking import chunk_lesson
from app.services.embedding import embed_lesson
from tests.conftest import EMBEDDING_CACHE

settings = get_settings()

# docker compose exec whisper bash -c 'RUN_EMBEDDING_REAL=1 pytest tests/test_embedding.py -s -v

@pytest.mark.skipif(not os.environ.get("RUN_EMBEDDING_REAL"), reason="Need RUN_EMBEDDING_REAL env var to run expensive embedding test.")
@pytest.mark.real
def test_embed_lesson(cached_word_segments, cached_language):
    # Runs embedding and caches output
    chunks = chunk_lesson(cached_word_segments, cached_language)
    
    assert len(chunks) > 0, "No chunks generated to embed!"
    
    embedded_chunks = embed_lesson(chunks)
    
    assert len(embedded_chunks) == len(chunks)
    assert len(embedded_chunks[0].vector) > 0, "Vector generation failed"
    
    with open(EMBEDDING_CACHE, "w", encoding="utf-8") as f:
        json.dump([chunk.model_dump() for chunk in embedded_chunks], f, indent=4)
