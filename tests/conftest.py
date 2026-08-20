import pytest
from pathlib import Path

from app.services.health import _check_embedder, _check_whisper, _check_reranker
from app.services.embedding import get_embedding_client

TEST_DIR = Path(__file__).parent
DATA_DIR = TEST_DIR / "data"
EMBEDDING_CACHE = DATA_DIR / "embedding_cache.json"
CHUNKING_OUTPUT = DATA_DIR / "chunks_output.json"


@pytest.fixture
def require_embedder():
    client = get_embedding_client()
    probe = _check_embedder(client)
    if not probe.get("ok"):
        pytest.skip(f"Embedder service offline / unreachable on GPU host: {probe.get('error')}")


@pytest.fixture
def require_whisper():
    probe = _check_whisper()
    if not probe.get("ok"):
        pytest.skip(f"Whisper service offline / unreachable on GPU host: {probe.get('error')}")


@pytest.fixture
def require_reranker():
    probe = _check_reranker()
    if not probe.get("ok"):
        pytest.skip(f"Reranker service offline / unreachable on GPU host: {probe.get('error')}")
