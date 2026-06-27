import gc
import logging
import subprocess
import torch
import whisperx
import requests

from pathlib import Path
from contextlib import contextmanager
from typing import List, Tuple, Dict, Any

from whisperx.utils import get_writer
from whisperx.asr import FasterWhisperPipeline
from whisperx.schema import (
    AlignedTranscriptionResult,
    SingleWordSegment,
)

from app.utils.caching import cache_during_dev
from app.core.config import get_settings
from app.core.exceptions import TranscriptionError, TranscriptUploadError

logger = logging.getLogger(__name__)

settings = get_settings()

_whisper_model: FasterWhisperPipeline | None = None

def get_whisper_model() -> FasterWhisperPipeline:
    global _whisper_model
    if _whisper_model is None:
        _whisper_model = whisperx.load_model(
            settings.WHISPER_MODEL_NAME, 
            device=settings.WHISPER_DEVICE, 
            compute_type=settings.WHISPER_COMPUTE_TYPE
        )
    return _whisper_model


@cache_during_dev(cache_dir= "./data/cache/")
def transcribe_lesson(video_url: str, audio_path: Path, vtt_path: Path, transcript_upload_url: str) -> Tuple[List[SingleWordSegment], str]:
    logger.info(f"Starting transcription pipeline for video: {video_url}")

    _download_audio(video_url, audio_path)
    
    audio = whisperx.load_audio(str(audio_path))
    result = _transcribe_audio(audio)
    
    aligned_result = _align_transcription(result, audio)
    
    _save_vtt_file(aligned_result, audio_path, vtt_path)
    
    _upload_vtt_file(vtt_path=vtt_path, upload_url=transcript_upload_url)
    
    all_words = _ensure_all_files_have_timestamps(aligned_result)

    return all_words, result["language"]


def _download_audio(video_url: str, audio_path: Path) -> None:
    command = [
        "ffmpeg",
        "-y",                 # Overwrite output files
        "-i", video_url,      # Input URL
        "-vn",                # Strip video
        "-ar", "16000",       # 16kHz sampling rate
        "-ac", "1",           # Mono channel
        "-c:a", "pcm_s16le",  # Uncompressed WAV codec
        str(audio_path)       # Output file path
    ]
    
    try:
        subprocess.run(command, check=True, capture_output=True, text=True)
        logger.info(f"Audio successfully downloaded and converted to WAV at: {audio_path}")

    except subprocess.CalledProcessError as e:
        logger.error(f"FFmpeg failed with exit code {e.returncode}.")
        logger.error(f"FFmpeg Error Output: {e.stderr}")
        raise TranscriptionError(f"Failed to extract audio from video: {video_url}") from e


def _transcribe_audio(audio: Any) -> Dict[str, Any]:
    logger.info(f"Transcribing on device: {settings.WHISPER_DEVICE} with model: {settings.WHISPER_MODEL_NAME}")

    try:
        model = get_whisper_model()
        result = model.transcribe(audio, batch_size=16)
    except Exception as e:
        raise TranscriptionError(f"Whisper transcription failed: {e}") from e

    logger.info("Transcription successful")
    return result


def _align_transcription(result: Dict[str, Any], audio: Any) -> AlignedTranscriptionResult:
    logger.info("Starting alignment...")
    
    language = result["language"]

    try:
        with _load_alignment_model(language) as (model_a, metadata):
            aligned_result: AlignedTranscriptionResult = whisperx.align(
                result["segments"],
                model_a,
                metadata,
                audio,
                settings.WHISPER_DEVICE, 
                return_char_alignments=False
            )
    except Exception as e:
        raise TranscriptionError(f"Alignment failed: {e}") from e

    # Writer needs language which is missing in AlignedTranscriptionResult
    aligned_result["language"] = language
    
    logger.info("Alignment successful")
        
    return aligned_result

# Use contextmanager so vram is automatically freed even in case of exceptions
@contextmanager
def _load_alignment_model(language: str):
    model, metadata = whisperx.load_align_model(
        language_code=language, 
        device=settings.WHISPER_DEVICE
    )
    
    try:
        yield model, metadata
    
    finally:
        logger.info("Cleaning up alignment model")
        del model
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()



def _save_vtt_file(aligned_result: AlignedTranscriptionResult, audio_path: Path, vtt_path: Path) -> None:
    logger.info(f"Saving transcription to SRT file: {vtt_path}")
    
    audio_path = Path(audio_path)
    vtt_path = Path(vtt_path)
    
    writer = get_writer("vtt", str(vtt_path.parent))
    
    writer_options = {
        "max_line_width": None,
        "max_line_count": None,
        "highlight_words": False
    }
    
    writer(aligned_result, str(audio_path.stem), writer_options)
    
def _upload_vtt_file(vtt_path: Path, upload_url: str) -> None:

    try:
        with open(vtt_path, 'rb') as f:
            file = {
                'transcript': ('transcript.vtt', f, 'text/vtt')
            }
            response = requests.post(
                upload_url, 
                files=file,
                timeout=10
            )
            
            response.raise_for_status()
    except requests.exceptions.RequestException as e:
        raise TranscriptUploadError(f"Failed to upload transcript to {upload_url}: {str(e)}") from e
        
    except OSError as e:
        raise TranscriptUploadError(f"Failed to read VTT file at {vtt_path}: {str(e)}") from e
    


def _ensure_all_files_have_timestamps(result: AlignedTranscriptionResult) -> List[SingleWordSegment]:
    all_words: List[SingleWordSegment] = []
    
    for segment in result["segments"]:
        s_start, s_end = segment["start"], segment["end"]
        seg_words: List[SingleWordSegment] = segment.get("words", [])

        for i, word in enumerate(seg_words):
            if "start" in word and "end" in word:
                all_words.append(word)
                continue

            start_time: float = s_start
            for j in range(i - 1, -1, -1):
                if "end" in seg_words[j]:
                    start_time = seg_words[j]["end"]
                    break
            
            end_time: float = s_end
            for j in range(i + 1, len(seg_words)):
                if "start" in seg_words[j]:
                    end_time = seg_words[j]["start"]
                    break

            word["start"] = start_time
            word["end"] = end_time
            all_words.append(word)
    
    return all_words