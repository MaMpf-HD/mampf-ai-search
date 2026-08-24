import json
from pathlib import Path

from app.services.chunking import chunk_lesson
from app.core.config import get_settings
from tests.conftest import CHUNKING_OUTPUT

settings = get_settings()

def test_chunk_lesson_logic():
    sample_words = [
        {"word": f"Wort-{i}", "start": float(i * 0.5), "end": float((i + 1) * 0.5), "score": 0.95}
        for i in range(50)
    ]
    chunks = chunk_lesson(sample_words, "de")
    
    CHUNKING_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with open(CHUNKING_OUTPUT, "w", encoding="utf-8") as f:
        json.dump([chunk.model_dump() for chunk in chunks], f, indent=4)
    
    assert isinstance(chunks, list)
    assert len(chunks) > 0, "It should create at least one chunk"
    
    for i, chunk in enumerate(chunks):
        assert chunk.index == i
        assert len(chunk.text) > 0
        assert chunk.start <= chunk.end
        assert chunk.language == "de"


def test_chunk_lesson_no_duplicate_tail_on_sentence_boundary():
    # 5 words, target size 3, 5th word ends with period
    sample_words = [
        {"word": f"word{i}", "start": float(i), "end": float(i + 1), "score": 1.0}
        for i in range(4)
    ]
    sample_words.append({"word": "final.", "start": 4.0, "end": 5.0, "score": 1.0})

    chunks = chunk_lesson(sample_words, "en", target_chunk_size=3, max_chunk_size=5, overlap_chunk_size=2)
    # Should produce exactly 1 chunk because the 5th word ends with '.' and all words are covered
    assert len(chunks) == 1
    assert chunks[0].text == "word0 word1 word2 word3 final."
