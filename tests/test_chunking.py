import json
from pathlib import Path

from app.services.chunking import chunk_lesson
from app.core.config import get_settings
from tests.conftest import CHUNKING_OUTPUT

settings = get_settings()

def test_chunk_lesson_logic(cached_word_segments, cached_language):
    # test chunking based on cached transcript
    chunks = chunk_lesson(cached_word_segments, cached_language)
    
    with open(CHUNKING_OUTPUT, "w", encoding="utf-8") as f:
        json.dump([chunk.model_dump() for chunk in chunks], f, indent=4)
    
    assert isinstance(chunks, list)
    assert len(chunks) > 0, "It should create at least one chunk"
    
    # Verify index sequence
    for i, chunk in enumerate(chunks):
        assert chunk.index == i
        assert len(chunk.text) > 0
        assert chunk.start <= chunk.end
        
    for chunk in chunks:
        words_in_chunk = chunk.text.split(" ")
        assert len(words_in_chunk) > 0
