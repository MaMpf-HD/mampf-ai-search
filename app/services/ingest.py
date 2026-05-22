from __future__ import annotations

import os
import logging
from pathlib import Path
from typing import Dict, List, Tuple, TYPE_CHECKING

from app.models.schemas import Chunk, ChunkWithEmbedding
from app.services.whisper import transcribe_lecture
from app.services.chunking import chunk_lecture
from app.services.embedding import embed_lecture
# from app.services.database import insert_db
from app.core.exceptions import TranscriptionError, ChunkingError, EmbeddingError, DatabaseError

# Only import for type checking, not imported on actual execution
if TYPE_CHECKING:
    from whisperx.asr import FasterWhisperPipeline
    from whisperx.schema import SingleWordSegment
    from openai import OpenAI

logger = logging.getLogger(__name__)

def ingest_lecture_pipeline(lecture_id: str,
                            video_url: Path,
                            metadata: Dict,
                            whisper_model: FasterWhisperPipeline,
                            whisper_device: str,
                            embedding_client: OpenAI):

    audio_path = f"/workspace/data/{lecture_id}.mp3"
    srt_path = f"/workspace/data/{lecture_id}.srt"
    
    try:
        word_segments, language = transcribe_lecture(video_url, audio_path, srt_path, whisper_model, whisper_device)
        
        chunks: List[Chunk] = chunk_lecture(word_segments, language)
        
        vectors: List[ChunkWithEmbedding] = embed_lecture(chunks, embedding_client)
        
        # insert_db(lecture_id, metadata, chunks, vectors)
        
        return {"status": "complete", "lecture_id": lecture_id}
    
    except TranscriptionError as e:
        logger.error(f"[{lecture_id}] Transcription failed: {e}")
        return {"status": "error", "stage": "transcription", "message": str(e)}
        
    except ChunkingError as e:
        logger.error(f"[{lecture_id}] Chunking failed: {e}")
        return {"status": "error", "stage": "chunking", "message": str(e)}
        
    except (EmbeddingError, DatabaseError) as e:
        logger.error(f"[{lecture_id}] Pipeline failed at {type(e).__name__}: {e}")
        return {"status": "error", "stage": type(e).__name__, "message": str(e)}
        
    except Exception as e:
        logger.critical(f"[{lecture_id}] Unexpected pipeline error: {e}")
        return {"status": "error", "stage": "unknown", "message": "An unexpected error occurred."}
        
    finally:
        # Clean up local audio file
        if os.path.exists(audio_path):
            os.remove(audio_path)