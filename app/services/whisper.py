from __future__ import annotations

import logging
import subprocess
import time
from pathlib import Path

import httpx
import requests

from app.core.config import get_settings
from app.core.exceptions import CacheMissError, TranscriptUploadError, TranscriptionError
from app.utils.caching import read_cache, write_cache

logger = logging.getLogger(__name__)
settings = get_settings()


def transcribe_lesson(
    video_url: str,
    audio_path: Path,
    vtt_path: Path,
    transcript_upload_url: str,
) -> tuple[list[dict], str]:
    """Download local media, submit it to the GPU service, and upload VTT."""

    audio_path = Path(audio_path)
    vtt_path = Path(vtt_path)

    # TODO: Unhappy that we currently have to handle caching here seperatly compared to embeddings and so on due to side effects.
    # TODO: Revisit once, we refactored transcribing to use register pattern and also store transcripts on the server to be used
    # in case the lecture was already ingested at one point but we want to redo the ingestion without retranscribing it.
    cache_key = {"video_url": video_url}
    cached_result = read_cache("transcription", cache_key)
    if cached_result is not None:
        words, language, vtt = cached_result
    else:
        if settings.DEVELOPMENT and settings.OFFLINE_MODE:
            raise CacheMissError(f"No offline cache entry for transcription: {video_url}")
        _download_audio(video_url, audio_path)
        words, language, vtt = _request_transcription(video_url, audio_path)
        write_cache("transcription", cache_key, (words, language, vtt))

    Path(vtt_path).parent.mkdir(parents=True, exist_ok=True)
    Path(vtt_path).write_text(vtt, encoding="utf-8")
    _upload_vtt_file(vtt_path, transcript_upload_url)
    return words, language


def _request_transcription(video_url: str, audio_path: Path) -> tuple[list[dict], str, str]:
    """Call the remote service using short, retryable polling requests."""
    base_url = settings.WHISPER_BASE_URL.rstrip("/")
    try:
        with audio_path.open("rb") as audio_file:
            response = httpx.post(
                f"{base_url}/submit",
                files={"audio": (audio_path.name, audio_file, "audio/wav")},
                timeout=settings.WHISPER_REQUEST_TIMEOUT,
            )
        response.raise_for_status()
        job_id = response.json()["job_id"]
    except (OSError, httpx.HTTPError, KeyError, ValueError) as exc:
        raise TranscriptionError(f"Could not submit audio to whisper service: {exc}") from exc

    deadline = time.monotonic() + settings.WHISPER_RESULT_TIMEOUT
    while time.monotonic() < deadline:
        try:
            response = httpx.get(
                f"{base_url}/result/{job_id}",
                timeout=settings.WHISPER_REQUEST_TIMEOUT,
            )
            response.raise_for_status()
            result = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Whisper polling failed, retrying: %s", exc)
            time.sleep(settings.WHISPER_POLL_INTERVAL)
            continue

        if result.get("status") == "done":
            return result["word_segments"], result["language"], result["vtt"]
        if result.get("status") == "error":
            raise TranscriptionError(result.get("error", "Remote transcription failed"))
        time.sleep(settings.WHISPER_POLL_INTERVAL)

    raise TranscriptionError("Timed out waiting for remote whisper transcription")


def _download_audio(video_url: str, audio_path: Path) -> None:
    Path(audio_path).parent.mkdir(parents=True, exist_ok=True)
    command = [
        "ffmpeg", "-y", "-i", video_url, "-vn", "-ar", "16000", "-ac", "1",
        "-c:a", "pcm_s16le", str(audio_path),
    ]
    try:
        subprocess.run(command, check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as exc:
        details = exc.stderr.strip() or exc.stdout.strip() or "no FFmpeg output"
        logger.error("FFmpeg failed for %s: %s", video_url, details)
        raise TranscriptionError(
            f"Failed to extract audio from video: {video_url}: {details}"
        ) from exc


def _upload_vtt_file(vtt_path: Path, upload_url: str) -> None:
    try:
        with Path(vtt_path).open("rb") as file:
            response = requests.post(
                upload_url,
                files={"transcript": ("transcript.vtt", file, "text/vtt")},
                timeout=10,
            )
            response.raise_for_status()
    except (requests.exceptions.RequestException, OSError) as exc:
        raise TranscriptUploadError(f"Failed to upload VTT to {upload_url}: {exc}") from exc
