"""
Important Security Disclainer: 
This endpoint is not secured through the code and must be secured through infrastructure so it is not publicly accessible.
"""


from __future__ import annotations

import gc
import logging
import shutil
import tempfile
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import mlx_whisper
import whisperx
from fastapi import FastAPI, File, HTTPException, UploadFile
from whisperx.schema import AlignedTranscriptionResult
from whisperx.utils import get_writer

from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()
app = FastAPI(title="MaMpfSearch Whisper service")
# We run whisper in a seperate thread so it doesn't block the api from responding to requests, however, we only allow one job at a time to avoid running out of GPU memory.
executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="whisper")
jobs: dict[str, dict[str, Any]] = {}
jobs_lock = threading.Lock()
# Whisper itself runs on the Apple GPU through MLX. The wav2vec2 alignment model
# is small and runs on the CPU.
ALIGN_DEVICE = "cpu"
# mlx_whisper downloads a model it cannot find locally. Fail at start instead.
if not Path(settings.WHISPER_MODEL_PATH).is_dir():
    raise RuntimeError(f"WHISPER_MODEL_PATH {settings.WHISPER_MODEL_PATH} is not a directory")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/submit")
async def submit(audio: UploadFile = File(...)):
    job_id = uuid.uuid4().hex
    job_dir = Path(tempfile.mkdtemp(prefix=f"mampf-whisper-{job_id}-"))
    # Never build the path from the client-supplied filename: an absolute or
    # "../" name would write outside job_dir, and _run_job removes the parent.
    # ffmpeg detects the format from the content, so no extension is needed.
    audio_path = job_dir / "audio"
    with audio_path.open("wb") as target:
        shutil.copyfileobj(audio.file, target)

    with jobs_lock:
        jobs[job_id] = {"status": "pending", "directory": job_dir}
    executor.submit(_run_job, job_id, audio_path)
    return {"job_id": job_id, "status": "pending"}


@app.get("/result/{job_id}")
def result(job_id: str):
    with jobs_lock:
        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Unknown transcription job")
        data = {key: value for key, value in job.items() if key != "directory"}
        if job.get("status") in ("done", "error"):
            jobs.pop(job_id, None)
        return data


def _run_job(job_id: str, audio_path: Path) -> None:
    try:
        words, language, vtt = _transcribe(audio_path)
        with jobs_lock:
            jobs[job_id].update(
                status="done",
                word_segments=words,
                language=language,
                vtt=vtt,
            )
    except Exception as exc:
        logger.exception("Whisper job %s failed", job_id)
        with jobs_lock:
            jobs[job_id].update(status="error", error=str(exc))
    finally:
        shutil.rmtree(audio_path.parent, ignore_errors=True)


def _transcribe(audio_path: Path) -> tuple[list[dict], str, str]:
    audio = whisperx.load_audio(str(audio_path))
    # mlx_whisper caches the loaded model between calls. Each 30 second window
    # is decoded independently so one bad window cannot derail the rest of a
    # long lecture.
    raw = mlx_whisper.transcribe(
        audio,
        path_or_hf_repo=settings.WHISPER_MODEL_PATH,
        condition_on_previous_text=False,
    )
    language = raw["language"]
    segments = [
        {"start": segment["start"], "end": segment["end"], "text": segment["text"]}
        for segment in raw["segments"]
    ]
    align_model, metadata = whisperx.load_align_model(
        language_code=language,
        device=ALIGN_DEVICE,
    )
    try:
        aligned: AlignedTranscriptionResult = whisperx.align(
            segments,
            align_model,
            metadata,
            audio,
            ALIGN_DEVICE,
            return_char_alignments=False,
        )
    finally:
        del align_model
        gc.collect()

    words = _ensure_all_words_have_timestamps(aligned)
    aligned["language"] = language
    vtt = _write_vtt(aligned, audio_path)
    return words, language, vtt


def _write_vtt(result: AlignedTranscriptionResult, audio_path: Path) -> str:
    output_dir = Path(tempfile.mkdtemp(prefix="mampf-vtt-"))
    try:
        get_writer("vtt", str(output_dir))(result, audio_path.stem, {
            "max_line_width": None,
            "max_line_count": None,
            "highlight_words": False,
        })
        return next(output_dir.glob("*.vtt")).read_text(encoding="utf-8")
    finally:
        shutil.rmtree(output_dir, ignore_errors=True)


def _ensure_all_words_have_timestamps(result: AlignedTranscriptionResult) -> list[dict]:
    words: list[dict] = []
    for segment in result["segments"]:
        segment_start, segment_end = segment["start"], segment["end"]
        segment_words = segment.get("words", [])
        for index, word in enumerate(segment_words):
            if "start" not in word or "end" not in word:
                word["start"] = next(
                    (segment_words[i]["end"] for i in range(index - 1, -1, -1) if "end" in segment_words[i]),
                    segment_start,
                )
                word["end"] = next(
                    (segment_words[i]["start"] for i in range(index + 1, len(segment_words)) if "start" in segment_words[i]),
                    segment_end,
                )
            words.append(word)
    return words
