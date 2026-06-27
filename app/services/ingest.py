from __future__ import annotations

import os
import logging
from pathlib import Path
from typing import Dict, List, Tuple, TYPE_CHECKING

from app.models.schemas import Chunk, ChunkWithEmbedding
from app.core.config import get_settings
from app.services.whisper import transcribe_lesson
from app.services.chunking import chunk_lesson
from app.services.embedding import embed_lesson
from app.services.database import insert_db
from app.core.exceptions import TranscriptionError, TranscriptUploadError, ChunkingError, EmbeddingError, DatabaseError

# Only import for type checking, not imported on actual execution
if TYPE_CHECKING:
    from whisperx.asr import FasterWhisperPipeline
    from whisperx.schema import SingleWordSegment
    from openai import OpenAI

logger = logging.getLogger(__name__)
settings = get_settings()


def ingest_media_pipeline(media_rails_id: int,
                           lecture_rails_id: int,
                           course_rails_id: int,
                           video_url: Path,
                           transcript_upload_url: str,
                           metadata: Dict,
                           lesson_rails_id: int | None = None):

    audio_path = f"{settings.AUDIO_DIR}/{media_rails_id}.wav"
    vtt_path = f"{settings.TRANSCRIPT_DIR}/{media_rails_id}.vtt"
    
    try:
        word_segments, language = transcribe_lesson(video_url, audio_path, vtt_path, transcript_upload_url)
        
        chunks: List[Chunk] = chunk_lesson(word_segments, language)
        
        vectors: List[ChunkWithEmbedding] = embed_lesson(chunks)
        
        insert_db(media_rails_id, lecture_rails_id, course_rails_id, vectors, lesson_rails_id)
        
        return {"status": "complete", "media_id": media_rails_id}
    
    except TranscriptionError as e:
        logger.exception(f"[{media_rails_id}] Transcription failed: {e}")
        # raise so error propagates and rq worker actually failes
        raise 
        # return {"status": "error", "stage": "transcription", "message": str(e)}
    
    except TranscriptUploadError as e:
        logger.exception(f"[{media_rails_id}] Transcription upload failed: {e}")
        raise
        
        
    except ChunkingError as e:
        logger.exception(f"[{media_rails_id}] Chunking failed: {e}")
        raise 
        # return {"status": "error", "stage": "chunking", "message": str(e)}

    except EmbeddingError as e:
        logger.exception(f"[{media_rails_id}] Embedding failed: {e}")
        raise 
        # return {"status": "error", "stage": "embedding", "message": str(e)}

    except DatabaseError as e:
        logger.exception(f"[{media_rails_id}] Database insertion failed: {e}")
        raise 
        # return {"status": "error", "stage": "database", "message": str(e)}
        
    except Exception as e:
        logger.exception(f"[{media_rails_id}] Unexpected pipeline error: {e}")
        raise 
        # return {"status": "error", "stage": "unknown", "message": "An unexpected error occurred."}
        
    finally:
        # Clean up local audio file
        if os.path.exists(audio_path):
            os.remove(audio_path)