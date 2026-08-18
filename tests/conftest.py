import pytest
from pathlib import Path
from unittest.mock import MagicMock
from openai import OpenAI
from app.models.schemas import ChunkWithEmbedding
from app.services.transcript_store import load_transcript

TEST_DIR = Path(__file__).parent
DATA_DIR = TEST_DIR / "data"
EMBEDDING_CACHE = DATA_DIR / "embedding_cache.json"
CHUNKING_OUTPUT = DATA_DIR / "chunks_output.json"

TEST_MEDIA_RAILS_ID = 0

@pytest.fixture
def cached_transcript():
    result = load_transcript(TEST_MEDIA_RAILS_ID)
    if result is None:
        pytest.skip(
            f"No transcript in store for media {TEST_MEDIA_RAILS_ID}. "
            "Run the whisper test first to generate it."
        )
    word_segments, language, _vtt = result
    return {"word_segments": word_segments, "language": language}


@pytest.fixture
def cached_word_segments(cached_transcript):
    return cached_transcript["word_segments"]


@pytest.fixture
def cached_language(cached_transcript):
    return cached_transcript["language"]


@pytest.fixture
def cached_embeddings():
    if not EMBEDDING_CACHE.exists():
        pytest.skip(f"No cached embeddings found at {EMBEDDING_CACHE}. Run the embedding test first to generate it.")

    with open(EMBEDDING_CACHE, "r", encoding="utf-8") as f:
        import json
        data = json.load(f)
        return [ChunkWithEmbedding(**item) for item in data]
