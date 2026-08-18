import os
import pytest

from app.services.whisper import transcribe_lesson
from app.services.transcript_store import save_transcript
from tests.conftest import TEST_MEDIA_RAILS_ID


@pytest.mark.skipif(not os.environ.get("RUN_WHISPER_REAL"), reason="Need RUN_WHISPER_REAL env var to run expensive whisper test.")
@pytest.mark.real
def test_transcribe_lesson():
    video_url = os.environ.get("MP4_TEST_URL")
    assert video_url, "Must provide MP4_TEST_URL env var."
    audio_path = "/workspace/tests/data/test_audio.wav"

    word_segments, language, vtt = transcribe_lesson(
        video_url=video_url,
        audio_path=audio_path,
    )

    assert len(word_segments) > 0, "No words detected!"

    save_transcript(TEST_MEDIA_RAILS_ID, word_segments, language, vtt)

    if os.path.exists(audio_path):
        os.remove(audio_path)
