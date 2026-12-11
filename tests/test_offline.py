from types import SimpleNamespace

import pytest

from app.core.config import get_settings
from app.utils.caching import cached
from app.services import embedding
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
def test_embedding_cache_is_separate_per_model(monkeypatch, tmp_path):
    settings = get_settings()
    monkeypatch.setattr(settings, "DEVELOPMENT", True)
    monkeypatch.setattr(settings, "CACHE_DIR", tmp_path)

    requested_models = []

    def create(model, input, timeout):
        requested_models.append(model)
        vector = [float(len(requested_models))]
        return SimpleNamespace(data=[SimpleNamespace(index=i, embedding=vector) for i in range(len(input))])

    client = SimpleNamespace(embeddings=SimpleNamespace(create=create))
    monkeypatch.setattr(embedding, "get_embedding_client", lambda: client)
    chunks = chunk_lesson(_words(), "en", target_chunk_size=2, max_chunk_size=3, overlap_chunk_size=1)

    def first_vector(model):
        monkeypatch.setattr(settings, "EMBEDDING_MODEL_NAME", model)
        return embedding.embed_lesson(chunks)[0].vector

    assert first_vector("model-a") == [1.0]
    assert first_vector("model-a") == [1.0]
    assert first_vector("model-b") == [2.0]
    assert requested_models == ["model-a", "model-b"]


@pytest.mark.offline
def test_transcript_store_roundtrip(monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "TRANSCRIPT_STORE_DIR", str(tmp_path))

    media_id = 42
    words = _words(10)
    language = "en"
    vtt_content = "WEBVTT\n\n00:00:00.000 --> 00:00:01.000\nword-0\n"

    assert load_transcript(media_id, video_version="v1") is None

    save_transcript(media_id, words, language, vtt_content, video_version="v1")

    loaded = load_transcript(media_id, video_version="v1")
    assert loaded is not None
    loaded_words, loaded_lang, loaded_vtt = loaded
    assert loaded_words == words
    assert loaded_lang == language
    assert loaded_vtt == vtt_content

    assert vtt_path(media_id, "v1").exists()


@pytest.mark.offline
def test_transcript_store_versions_do_not_interfere(monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "TRANSCRIPT_STORE_DIR", str(tmp_path))

    media_id = 100
    words = _words(5)
    language = "en"
    vtt_content = "WEBVTT\n\n00:00:00.000 --> 00:00:01.000\nword-0\n"

    save_transcript(media_id, words, language, vtt_content, video_version="v1")
    assert vtt_path(media_id, "v1").exists()
    assert load_transcript(media_id, video_version="v2") is None
    assert vtt_path(media_id, "v1").exists()

    newer_vtt = vtt_content.replace("word-0", "replacement")
    save_transcript(media_id, words, language, newer_vtt, video_version="v2")
    assert load_transcript(media_id, video_version="v1")[2] == vtt_content
    assert load_transcript(media_id, video_version="v2")[2] == newer_vtt

    from app.services.transcript_store import delete_transcript
    assert delete_transcript(media_id, "v1") is True
    assert not vtt_path(media_id, "v1").exists()
    assert vtt_path(media_id, "v2").exists()


@pytest.mark.offline
def test_overlapping_ingests_use_their_own_files(monkeypatch, tmp_path):
    from app.services import ingest

    monkeypatch.setattr(get_settings(), "TRANSCRIPT_STORE_DIR", tmp_path / "transcripts")
    monkeypatch.setattr(get_settings(), "AUDIO_DIR", tmp_path / "audio")
    audio_paths = []
    uploads = {}

    def transcribe(video_url, audio_path):
        audio_paths.append(audio_path)
        audio_path.parent.mkdir(parents=True, exist_ok=True)
        audio_path.write_text(video_url, encoding="utf-8")
        return _words(), "en", f"WEBVTT\n{video_url}\n"

    def upload(path, url):
        if url == "v1":
            run("v2")
        uploads[url] = path.read_text(encoding="utf-8")

    def run(version):
        ingest.ingest_media_pipeline(
            media_rails_id=42,
            course_rails_id=1,
            video_url=version,
            transcript_upload_url=version,
            metadata={},
            video_version=version,
        )

    monkeypatch.setattr(ingest, "transcribe_lesson", transcribe)
    monkeypatch.setattr(ingest, "upload_vtt_file", upload)
    monkeypatch.setattr(ingest, "chunk_lesson", lambda words, language: [])
    monkeypatch.setattr(ingest, "embed_lesson", lambda chunks: [])
    monkeypatch.setattr(ingest, "insert_db", lambda *args: None)

    run("v1")

    assert uploads == {"v1": "WEBVTT\nv1\n", "v2": "WEBVTT\nv2\n"}
    assert len(set(audio_paths)) == 2
    assert all(not path.exists() for path in audio_paths)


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
