import os
import json
import pytest

from app.services.whisper import transcribe_lesson
from tests.conftest import TRANSCRIPT_CACHE

@pytest.mark.skipif(not os.environ.get("RUN_WHISPER_REAL"), reason="Need RUN_WHISPER_REAL env var to run expensive whisper test.")
@pytest.mark.real
def test_transcribe_lesson(monkeypatch):
    video_url = os.environ.get("MP4_TEST_URL")
    assert video_url, "Must provide MP4_TEST_URL env var."
    audio_path = "/workspace/tests/data/test_audio.wav"
    vtt_path = "/workspace/tests/data/test_audio.vtt"
    monkeypatch.setattr("app.services.whisper._upload_vtt_file", lambda *_args, **_kwargs: None)

    word_segments, language = transcribe_lesson(
        video_url=video_url,
        audio_path=audio_path,
        vtt_path=vtt_path,
        transcript_upload_url="http://unused.invalid/transcript",
    )
    
    assert len(word_segments) > 0, "No words detected!"
    
    with open(TRANSCRIPT_CACHE, "w", encoding="utf-8") as f:
        json.dump({"word_segments": word_segments, "language": language}, f, indent=4)
        
    if os.path.exists(audio_path):
        os.remove(audio_path)
    if os.path.exists(vtt_path):
        os.remove(vtt_path)
