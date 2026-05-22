import os
from typing import List, Tuple
from app.core.config import settings

import whisperx
import subprocess
import gc
import torch
import logging
from whisperx.utils import get_writer
from whisperx.asr import FasterWhisperPipeline
from whisperx.schema import (
    AlignedTranscriptionResult,
    SingleWordSegment,
)

logger: logging.Logger = logging.getLogger(__name__)

_whisper_model: FasterWhisperPipeline = None

def get_whisper_model() -> FasterWhisperPipeline:

    global _whisper_model

    if _whisper_model is None:
        _whisper_model = whisperx.load_model(
            settings.WHISPER_MODEL_NAME, 
            device=settings.WHISPER_DEVICE, 
            compute_type=settings.WHISPER_COMPUTE_TYPE
        )
    
    return _whisper_model


def transcribe_lecture(video_url, audio_path, srt_path) -> Tuple[List[SingleWordSegment], str]:
    
    logger.info(f"Starting transcription for video: {video_url}")
    
    command = [
        "ffmpeg",
        "-y",                 # Overwrite output files without asking
        "-i", video_url,      # Input URL
        "-vn",                # Disable video processing (strips video)
        "-ar", "16000",       # Set audio sampling rate to 16kHz
        "-ac", "1",           # Set audio channels to 1 (mono)
        "-c:a", "pcm_s16le",  # Use uncompressed WAV codec
        audio_path            # Output file path
    ]
    
    subprocess.run(command, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    
    logger.info(f"Audio downloaded and converted to WAV format at: {audio_path}")
    logger.info(f"Transcribing on device: {settings.WHISPER_DEVICE} with model: {settings.WHISPER_MODEL_NAME}")

    audio = whisperx.load_audio(audio_path)
    model = get_whisper_model()
    result = model.transcribe(audio, batch_size=16)
    
    logger.info(f"Transcription successful")
    logger.info(f"Starting alignment...")

    model_a, metadata = whisperx.load_align_model(
        language_code=result["language"], device=settings.WHISPER_DEVICE
    )
    aligned_result: AlignedTranscriptionResult = whisperx.align(
        result["segments"], model_a, metadata, audio, settings.WHISPER_DEVICE, 
        return_char_alignments=False
    )

    # for some reason alignment doesn't keep the language which is necessary for the writer.
    aligned_result["language"] = result["language"]
    logger.info(f"Alignment successful, cleaning up resources...")
    
    # Free up VRAM 
    # Can be removed to speed up ingestion by about 30-40 seconds, but would block a lot of VRAM permanently.
    del model_a
    gc.collect()
    torch.cuda.empty_cache()

    logger.info(f"Saving transcription to SRT file: {srt_path}")
    writer = get_writer("srt", os.path.dirname(srt_path))
    
    writer_options = {
        "max_line_width": None,
        "max_line_count": None,
        "highlight_words": False
    }
    
    # Removes file extension from srt_path for the writer
    writer(aligned_result, audio_path.split('/')[-1].replace('.wav', ''), writer_options)

    all_words: List[SingleWordSegment] = []
    # Not all words have a timestamp for cases where alignment is uncertain.
    # To ensure that every word has one, we approximate missing timestamps based on the nearest words with timestamp.
    for segment in aligned_result["segments"]:
        s_start, s_end = segment["start"], segment["end"]
        seg_words: List[SingleWordSegment] = segment.get("words", [])

        for i, word in enumerate(seg_words):
            # Best case: Timestamps exist
            if "start" in word and "end" in word:
                all_words.append(word)
                continue

            # Fallback: Use timestamps of nearest words in segment (if not on boundary)
            # Look back for the nearest 'end'
            start_time: float = s_start
            for j in range(i - 1, -1, -1):
                if "end" in seg_words[j]:
                    start_time = seg_words[j]["end"]
                    break
            
            # Look forward for the nearest 'start'
            end_time: float = s_end
            for j in range(i + 1, len(seg_words)):
                if "start" in seg_words[j]:
                    end_time = seg_words[j]["start"]
                    break

            word["start"] = start_time
            word["end"] = end_time
            all_words.append(word)

    return all_words, result["language"]