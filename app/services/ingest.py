from __future__ import annotations

import os
import logging
from pathlib import Path
from typing import Dict, List, TYPE_CHECKING

from app.models.schemas import Chunk, ChunkWithEmbedding
from app.core.config import get_settings
from app.services.whisper import transcribe_lesson, upload_vtt_file
from app.services.transcript_store import load_transcript, save_transcript, vtt_path
from app.services.chunking import chunk_lesson
from app.services.embedding import embed_lesson
from app.services.database import insert_db
from app.core.exceptions import TranscriptionError, TranscriptUploadError, ChunkingError, EmbeddingError, DatabaseError

# Only import for type checking, not imported on actual execution
if TYPE_CHECKING:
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

    audio_path = Path(f"{settings.AUDIO_DIR}/{media_rails_id}.wav")

    try:
        stored = load_transcript(media_rails_id)
        if stored is not None:
            logger.info("[%d] Using cached transcript.", media_rails_id)
            word_segments, language, vtt = stored
        else:
            logger.info("[%d] No cached transcript, requesting transcription...", media_rails_id)
            word_segments, language, vtt = transcribe_lesson(video_url, audio_path)
            save_transcript(media_rails_id, word_segments, language, vtt)

        upload_vtt_file(vtt_path(media_rails_id), transcript_upload_url)

        chunks: List[Chunk] = chunk_lesson(word_segments, language)
        vectors: List[ChunkWithEmbedding] = embed_lesson(chunks)
        insert_db(media_rails_id, lecture_rails_id, course_rails_id, vectors, lesson_rails_id)

        return {"status": "complete", "media_id": media_rails_id}

    except TranscriptionError as e:
        logger.exception(f"[{media_rails_id}] Transcription failed: {e}")
        raise

    except TranscriptUploadError as e:
        logger.exception(f"[{media_rails_id}] Transcription upload failed: {e}")
        raise

    except ChunkingError as e:
        logger.exception(f"[{media_rails_id}] Chunking failed: {e}")
        raise

    except EmbeddingError as e:
        logger.exception(f"[{media_rails_id}] Embedding failed: {e}")
        raise

    except DatabaseError as e:
        logger.exception(f"[{media_rails_id}] Database insertion failed: {e}")
        raise

    except Exception as e:
        logger.exception(f"[{media_rails_id}] Unexpected pipeline error: {e}")
        raise

    finally:
        # Clean up local audio file
        if os.path.exists(audio_path):
            os.remove(audio_path)
