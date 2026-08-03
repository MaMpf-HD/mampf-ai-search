import pytest

from app.core.config import get_settings
from app.core.exceptions import CacheMissError
from app.utils.caching import cached
from app.services.chunking import chunk_lesson


def _words(count=4):
    return [
        {"word": f"word-{index}", "start": float(index), "end": float(index + 1), "score": 1.0}
        for index in range(count)
    ]


@pytest.mark.offline
def test_chunking_runs_without_model_services():
    chunks = chunk_lesson(_words(), "en", target_chunk_size=2, max_chunk_size=3, overlap_chunk_size=1)
    assert chunks
    assert all(chunk.language == "en" for chunk in chunks)


@pytest.mark.offline
def test_offline_cache_hit_and_miss(monkeypatch, tmp_path):
    settings = get_settings()
    monkeypatch.setattr(settings, "DEVELOPMENT", True)
    monkeypatch.setattr(settings, "OFFLINE_MODE", False)
    monkeypatch.setattr(settings, "CACHE_DIR", tmp_path)

    calls = []

    @cached("example")
    def remote(value):
        calls.append(value)
        return {"value": value}

    assert remote("cached") == {"value": "cached"}
    assert remote("cached") == {"value": "cached"}
    assert calls == ["cached"]

    monkeypatch.setattr(settings, "OFFLINE_MODE", True)
    assert remote("cached") == {"value": "cached"}
    with pytest.raises(CacheMissError):
        remote("missing")
