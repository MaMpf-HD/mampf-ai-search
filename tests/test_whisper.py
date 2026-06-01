import os
import json
import pytest

# if tests run on api container, this will skip, as this test must run on whisper worker.
whisperx = pytest.importorskip("whisperx")

from app.core.config import get_settings
from app.services.whisper import transcribe_lecture
from tests.conftest import TRANSCRIPT_CACHE

settings = get_settings()

# To run execute the following command in /docker
# docker compose exec whisper bash -c 'RUN_WHISPER_REAL=1 MP4_TEST_URL="https://mampf.mathi.uni-heidelberg.de/mediaforward/medium/53310/video/3baeab738e9f5a69f6b5bd61c4bc04aa.mp4" pytest tests/test_whisper.py -s -v'

@pytest.mark.skipif(not os.environ.get("RUN_WHISPER_REAL"), reason="Need RUN_WHISPER_REAL env var to run expensive whisper test.")
def test_transcribe_lecture():
    video_url = os.environ.get("MP4_TEST_URL")
    assert video_url, "Must provide MP4_TEST_URL env var."
    
    whisper_model = whisperx.load_model(
        settings.WHISPER_MODEL_NAME, 
        settings.WHISPER_DEVICE, 
        compute_type=settings.WHISPER_COMPUTE_TYPE
    )
    
    audio_path = "/workspace/tests/data/test_audio.wav"
    srt_path = "/workspace/tests/data/test_audio.srt"
    
    word_segments = transcribe_lecture(
        video_url=video_url,
        audio_path=audio_path,
        srt_path=srt_path,
        model=whisper_model,
        device=settings.WHISPER_DEVICE
    )
    
    assert len(word_segments) > 0, "No words detected!"
    
    with open(TRANSCRIPT_CACHE, "w", encoding="utf-8") as f:
        json.dump(word_segments, f, indent=4)
        
    if os.path.exists(audio_path):
        os.remove(audio_path)
    if os.path.exists(srt_path):
        os.remove(srt_path)