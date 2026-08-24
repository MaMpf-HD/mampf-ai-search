from __future__ import annotations

import logging

from app.core.config import get_settings
from app.core.exceptions import ChunkingError
from app.models.schemas import Chunk, SingleWordSegmentSchema
from typing import List

    
logger = logging.getLogger(__name__)

settings = get_settings()

def chunk_lesson(word_segments: List[SingleWordSegmentSchema],
                  language: str,
                  target_chunk_size: int =settings.TARGET_CHUNK_SIZE,
                  max_chunk_size: int =settings.MAX_CHUNK_SIZE,
                  overlap_chunk_size: int =settings.OVERLAP_CHUNK_SIZE) -> List[Chunk]:
    
    if not word_segments:
        raise ChunkingError("No word segments provided for chunking.")
        
    chunks = []
    current_words: List[SingleWordSegmentSchema] = [] 
    last_chunk_end_word_idx = -1
    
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
            last_chunk_end_word_idx = i
            # keep some of the words at the end for the overlap:
            current_words = current_words[-overlap_chunk_size:]
    
    # handle final words only if new words arrived after the last chunk
    if current_words and last_chunk_end_word_idx < len(word_segments) - 1:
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