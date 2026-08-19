from __future__ import annotations

import logging
import subprocess
import time
from pathlib import Path
from typing import List
from urllib.parse import urlsplit

import httpx
import requests
from pydantic import TypeAdapter

from app.core.config import get_settings
from app.core.exceptions import CacheMissError, TranscriptUploadError, TranscriptionError
from app.core.security import create_api_token
from app.models.schemas import SingleWordSegmentSchema

logger = logging.getLogger(__name__)
settings = get_settings()

_words_validator = TypeAdapter(List[SingleWordSegmentSchema])


def transcribe_lesson(
    video_url: str,
    audio_path: Path,
) -> tuple[List[SingleWordSegmentSchema], str, str]:

    if settings.DEVELOPMENT and settings.OFFLINE_MODE:
        raise CacheMissError(f"No offline cache entry for transcription: {video_url}")

    _download_audio(video_url, audio_path)
    words, language, vtt = _request_transcription(audio_path)
    return words, language, vtt


def _request_transcription(audio_path: Path) -> tuple[List[SingleWordSegmentSchema], str, str]:
    audio_path = Path(audio_path)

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
        if settings.DEVELOPMENT:
            raise TranscriptionError(
                f"Whisper service is unreachable at {base_url} and no cached transcript exists for this media. "
                "In offline development, use preseeded media IDs (8, 9, 10) or connect to the GPU service."
            ) from exc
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
            words = _words_validator.validate_python(result["word_segments"])
            return words, result["language"], result["vtt"]
        if result.get("status") == "error":
            raise TranscriptionError(result.get("error", "Remote transcription failed"))
        time.sleep(settings.WHISPER_POLL_INTERVAL)

    raise TranscriptionError("Timed out waiting for remote whisper transcription")


def _generate_bearer_token(target_url: str) -> str:
    configured_secrets = [s.strip() for s in settings.MAMPF_API_SECRET.split(",") if s.strip()]
    if not configured_secrets:
        raise ValueError("MAMPF_API_SECRET is not configured")
    scope = urlsplit(target_url).path
    return create_api_token(secret=configured_secrets[0], scope=scope)


def _download_audio(video_url: str, audio_path: Path) -> None:
    Path(audio_path).parent.mkdir(parents=True, exist_ok=True)
    try:
        token = _generate_bearer_token(video_url)
    except ValueError as exc:
        logger.error("Failed to generate API token for audio download from %s: %s", video_url, exc)
        raise TranscriptionError(f"Cannot download audio: {exc}") from exc

    command = [
        "ffmpeg", "-y",
        "-protocol_whitelist", "http,https,tcp,tls",
        "-headers", f"Authorization: Bearer {token}\r\n",
        "-i", video_url,
        "-vn", "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(audio_path),
    ]
    try:
        subprocess.run(command, check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as exc:
        details = exc.stderr.strip() or exc.stdout.strip() or "no FFmpeg output"
        logger.error("FFmpeg failed for %s: %s", video_url, details)
        raise TranscriptionError(
            f"Failed to extract audio from video: {video_url}: {details}"
        ) from exc


def upload_vtt_file(vtt_path: Path, upload_url: str) -> None:
    try:
        token = _generate_bearer_token(upload_url)
    except ValueError as exc:
        logger.error("Failed to generate API token for VTT upload to %s: %s", upload_url, exc)
        raise TranscriptUploadError(f"Cannot upload VTT: {exc}") from exc

    try:
        with Path(vtt_path).open("rb") as file:
            response = requests.post(
                upload_url,
                headers={"Authorization": f"Bearer {token}"},
                files={"transcript": ("transcript.vtt", file, "text/vtt")},
                timeout=10,
            )
            response.raise_for_status()
    except (requests.exceptions.RequestException, OSError) as exc:
        raise TranscriptUploadError(f"Failed to upload VTT to {upload_url}: {exc}") from exc
