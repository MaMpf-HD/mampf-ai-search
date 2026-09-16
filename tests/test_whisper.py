import os
import pytest

from app.services.whisper import transcribe_lesson
from app.services.transcript_store import save_transcript

TEST_MEDIA_RAILS_ID = 9999


@pytest.mark.real
def test_transcribe_lesson(require_whisper):
    video_url = os.environ.get("MP4_TEST_URL")
    if not video_url:
        pytest.skip("Must provide MP4_TEST_URL env var to run real transcription test.")
    audio_path = "/workspace/tests/data/test_audio.wav"

    word_segments, language, vtt = transcribe_lesson(
        video_url=video_url,
        audio_path=audio_path,
    )

    assert len(word_segments) > 0, "No words detected!"

    save_transcript(TEST_MEDIA_RAILS_ID, word_segments, language, vtt,
                    video_version="test-version")

    if os.path.exists(audio_path):
        os.remove(audio_path)
