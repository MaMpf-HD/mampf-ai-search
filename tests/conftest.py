import json
import pytest
from pathlib import Path
from unittest.mock import MagicMock
from openai import OpenAI
from app.models.schemas import ChunkWithEmbedding

TEST_DIR = Path(__file__).parent
DATA_DIR = TEST_DIR / "data"
TRANSCRIPT_CACHE = DATA_DIR / "transcript_cache.json"
EMBEDDING_CACHE = DATA_DIR / "embedding_cache.json"
CHUNKING_OUTPUT = DATA_DIR / "chunks_output.json"

@pytest.fixture
def cached_transcript():
    if not TRANSCRIPT_CACHE.exists():
        pytest.skip(f"No cached transcript found at {TRANSCRIPT_CACHE}. Run the whisper test first to generate it.")
    
    with open(TRANSCRIPT_CACHE, "r", encoding="utf-8") as f:
        data = json.load(f)
        if isinstance(data, list):
            return {"word_segments": data, "language": "de"}
        return data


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
        data = json.load(f)
        return [ChunkWithEmbedding(**item) for item in data]
