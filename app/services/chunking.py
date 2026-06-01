from __future__ import annotations

import logging

from app.core.config import get_settings
from app.core.exceptions import ChunkingError
from app.models.schemas import Chunk
from typing import TypedDict, List, TYPE_CHECKING

if TYPE_CHECKING:
    from whisperx.schema import SingleWordSegment

    
logger = logging.getLogger(__name__)

settings = get_settings()

def chunk_lecture(word_segments: List[SingleWordSegment],
                  language: str,
                  target_chunk_size: int =settings.TARGET_CHUNK_SIZE,
                  max_chunk_size: int =settings.MAX_CHUNK_SIZE,
                  overlap_chunk_size: int =settings.OVERLAP_CHUNK_SIZE) -> List[Chunk]:
    
    if not word_segments:
        raise ChunkingError("No word segments provided for chunking.")
        
    chunks = []
    current_words: List[SingleWordSegment] = [] 
    
    for i, word_data in enumerate(word_segments):
        current_words.append(word_data)
        
        if len(current_words) < target_chunk_size:
            continue

        if word_data['word'].strip().endswith(('.', '?', '!')) or len(current_words) >= max_chunk_size:
            chunk_text = " ".join([w["word"] for w in current_words])
            chunks.append(
                Chunk(
                    text=chunk_text.strip(),
                    start=current_words[0]["start"],
                    end=current_words[-1]["end"],
                    index=len(chunks),
                    language=language,
                    word_segments=current_words
                )
            )
            # keep some of the words at the end for the overlap:
            current_words = current_words[-overlap_chunk_size:]
    
    # handle final words
    if current_words:
        chunk_text = " ".join([w["word"] for w in current_words])
        chunks.append(
            Chunk(
                text=chunk_text.strip(),
                start=current_words[0]["start"],
                end=current_words[-1]["end"],
                index=len(chunks),
                language=language,
                word_segments=current_words
            )
        )
    
    logger.info(f"Created {len(chunks)} chunks from transcript.")
    return chunks