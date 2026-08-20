import pytest

from app.core.config import get_settings
from app.utils.caching import cached
from app.services.chunking import chunk_lesson
from app.services.transcript_store import load_transcript, save_transcript, vtt_path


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
def test_cache_hit_in_dev_and_bypass_in_prod(monkeypatch, tmp_path):
    settings = get_settings()
    monkeypatch.setattr(settings, "DEVELOPMENT", True)
    monkeypatch.setattr(settings, "CACHE_DIR", tmp_path)

    calls = []

    @cached("example")
    def remote(value):
        calls.append(value)
        return {"value": value}

    # In development mode: first call executes, second call is cached
    assert remote("cached") == {"value": "cached"}
    assert remote("cached") == {"value": "cached"}
    assert calls == ["cached"]

    # In production mode (DEVELOPMENT=False): cache is bypassed entirely
    monkeypatch.setattr(settings, "DEVELOPMENT", False)
    assert remote("cached") == {"value": "cached"}
    assert calls == ["cached", "cached"]


@pytest.mark.offline
def test_transcript_store_roundtrip(monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "TRANSCRIPT_STORE_DIR", str(tmp_path))

    media_id = 42
    words = _words(10)
    language = "en"
    vtt_content = "WEBVTT\n\n00:00:00.000 --> 00:00:01.000\nword-0\n"

    assert load_transcript(media_id) is None

    save_transcript(media_id, words, language, vtt_content)

    loaded = load_transcript(media_id)
    assert loaded is not None
    loaded_words, loaded_lang, loaded_vtt = loaded
    assert loaded_words == words
    assert loaded_lang == language
    assert loaded_vtt == vtt_content

    assert vtt_path(media_id).exists()


@pytest.mark.offline
def test_query_embedding_offline_fallback(monkeypatch, tmp_path):
    settings = get_settings()
    monkeypatch.setattr(settings, "DEVELOPMENT", True)
    monkeypatch.setattr(settings, "CACHE_DIR", tmp_path)

    import app.services.embedding as embedding_module
    from openai import OpenAI
    # Force client to point to unreachable mock so it deterministically tests offline fallback
    monkeypatch.setattr(
        embedding_module,
        "_embedding_client",
        OpenAI(base_url="http://127.0.0.1:59999/v1", api_key="local", max_retries=0, timeout=0.5)
    )

    from app.services.search import _get_embedding

    vector = _get_embedding("Vektorraum")
    assert isinstance(vector, list)
    assert len(vector) == settings.EMBEDDING_DIM
    # Verify non-zero vector to ensure pgvector cosine distance safety
    assert any(x != 0.0 for x in vector)


@pytest.mark.offline
def test_reranking_offline_random_scores(monkeypatch, tmp_path):
    settings = get_settings()
    monkeypatch.setattr(settings, "DEVELOPMENT", True)
    monkeypatch.setattr(settings, "CACHE_DIR", tmp_path)

    import app.services.reranking as reranking_module
    import httpx
    # Force client to point to unreachable mock so it deterministically tests offline fallback
    monkeypatch.setattr(
        reranking_module,
        "_reranking_client",
        httpx.Client(base_url="http://127.0.0.1:59999", timeout=0.5)
    )

    sentences = ["Satz 1 über Vektoren.", "Satz 2 über Matrizen.", "Satz 3 über Determinanten."]
    scores = reranking_module.score_relevance("Vektoren", sentences)

    assert len(scores) == len(sentences)
    assert all(0.15 <= s <= 0.95 for s in scores)


@pytest.mark.offline
def test_whisper_offline_explicit_error(monkeypatch, tmp_path):
    settings = get_settings()
    monkeypatch.setattr(settings, "DEVELOPMENT", True)
    monkeypatch.setattr(settings, "WHISPER_BASE_URL", "http://127.0.0.1:59999")

    from app.services import whisper
    from app.core.exceptions import TranscriptionError

    dummy_audio = tmp_path / "test.wav"
    dummy_audio.write_bytes(b"dummy")
    monkeypatch.setattr(whisper, "_download_audio", lambda url, path: None)

    with pytest.raises(TranscriptionError, match="no cached transcript exists"):
        whisper.transcribe_lesson("http://example.com/video.mp4", dummy_audio)

