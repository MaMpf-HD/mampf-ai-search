from __future__ import annotations

import os
import logging
from pathlib import Path
from typing import Dict, List, Tuple, TYPE_CHECKING

from app.models.schemas import Chunk, ChunkWithEmbedding
from app.services.whisper import transcribe_lecture
from app.services.chunking import chunk_lecture
from app.services.embedding import embed_lecture
from app.services.database import insert_db
from app.core.exceptions import TranscriptionError, ChunkingError, EmbeddingError, DatabaseError

# Only import for type checking, not imported on actual execution
if TYPE_CHECKING:
    from whisperx.asr import FasterWhisperPipeline
    from whisperx.schema import SingleWordSegment
    from openai import OpenAI

logger = logging.getLogger(__name__)


def ingest_lecture_pipeline(lecture_id: str, # rails_id from the original lecture
                            course_id: str,  # rails_id from the original lecture
                            video_url: Path,
                            metadata: Dict):

    audio_path = f"/workspace/data/{lecture_id}.wav"
    srt_path = f"/workspace/data/{lecture_id}.srt"
    
    try:
        word_segments, language = transcribe_lecture(video_url, audio_path, srt_path)
        
        chunks: List[Chunk] = chunk_lecture(word_segments, language)
        
        vectors: List[ChunkWithEmbedding] = embed_lecture(chunks)
        
        insert_db(lecture_id, course_id, vectors)
        
        return {"status": "complete", "lecture_id": lecture_id}
    
    except TranscriptionError as e:
        logger.exception(f"[{lecture_id}] Transcription failed: {e}")
        # raise so error propagates and rq worker actually failes
        raise 
        # return {"status": "error", "stage": "transcription", "message": str(e)}
        
    except ChunkingError as e:
        logger.exception(f"[{lecture_id}] Chunking failed: {e}")
        raise 
        # return {"status": "error", "stage": "chunking", "message": str(e)}

    except EmbeddingError as e:
        logger.exception(f"[{lecture_id}] Embedding failed: {e}")
        raise 
        # return {"status": "error", "stage": "embedding", "message": str(e)}

    except DatabaseError as e:
        logger.exception(f"[{lecture_id}] Database insertion failed: {e}")
        raise 
        # return {"status": "error", "stage": "database", "message": str(e)}
        
    except Exception as e:
        logger.exception(f"[{lecture_id}] Unexpected pipeline error: {e}")
        raise 
        # return {"status": "error", "stage": "unknown", "message": "An unexpected error occurred."}
        
    finally:
        # Clean up local audio file
        if os.path.exists(audio_path):
            os.remove(audio_path)