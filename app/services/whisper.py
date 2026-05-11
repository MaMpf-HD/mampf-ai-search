import whisperx
import subprocess
import gc
import torch
import logging
from whisperx.utils import get_writer

logger = logging.getLogger(__name__)

def transcribe_lecture(video_url, audio_path, srt_path, model, device):
    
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
    logger.info(f"Transcribing with model: {model._get_model_name()} on device: {device}")

    audio = whisperx.load_audio(audio_path)
    result = model.transcribe(audio, batch_size=16)
    
    logger.info(f"Transcription successful")
    logger.info(f"Starting alignment...")

    model_a, metadata = whisperx.load_align_model(
        language_code=result["language"], device=device
    )
    aligned_result = whisperx.align(
        result["segments"], model_a, metadata, audio, device, 
        return_char_alignments=False
    )
    
    logger.info(f"Alignment successful, cleaning up resources...")
    
    # Free up VRAM 
    # Can be removed to speed up ingestion by about 30-40 seconds, but would block a lot of VRAM permanently.
    del model_a
    gc.collect()
    torch.cuda.empty_cache()

    logger.info(f"Saving transcription to SRT file: {srt_path}")
    writer = get_writer("srt", "/workspace/data/")
    # Removes file extension from srt_path for the writer
    writer(aligned_result, audio_path.split('/')[-1].replace('.wav', ''), {})

    words = []
    for segment in aligned_result["segments"]:
        for word in segment.get("words", []):
            if "start" in word and "end" in word:
                words.append({
                    "word": word["word"],
                    "start": word["start"],
                    "end": word["end"]
                })
    return words