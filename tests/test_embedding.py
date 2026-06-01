import os
import json
import pytest
from openai import OpenAI

from app.core.config import get_settings
from app.services.chunking import chunk_lecture
from app.services.embedding import embed_lecture
from tests.conftest import EMBEDDING_CACHE

settings = get_settings()

# docker compose exec whisper bash -c 'RUN_EMBEDDING_REAL=1 pytest tests/test_embedding.py -s -v

@pytest.mark.skipif(not os.environ.get("RUN_EMBEDDING_REAL"), reason="Need RUN_EMBEDDING_REAL env var to run expensive embedding test.")
def test_embed_lecture(cached_transcript):
    # Runs embedding and caches output
    chunks = chunk_lecture(cached_transcript)
    
    assert len(chunks) > 0, "No chunks generated to embed!"
    
    real_client = OpenAI(
        base_url=settings.EMBEDDING_BASE_URL,
        api_key="local"
    )
    
    embedded_chunks = embed_lecture(chunks, real_client)
    
    assert len(embedded_chunks) == len(chunks)
    assert len(embedded_chunks[0].vector) > 0, "Vector generation failed"
    
    with open(EMBEDDING_CACHE, "w", encoding="utf-8") as f:
        json.dump([chunk.model_dump() for chunk in embedded_chunks], f, indent=4)
