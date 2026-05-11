from __future__ import annotations

import logging

from typing import List, TYPE_CHECKING
from app.models.schemas import Chunk, ChunkWithEmbedding
from app.core.config import Settings

if TYPE_CHECKING:
    from openai import OpenAI

logger = logging.getLogger(__name__)

def embed_lecture(chunks: List[Chunk], embedding_client: OpenAI) -> List[ChunkWithEmbedding]:
    
    logger.info(f"Embedding {len(chunks)} chunks")
    
    chunk_texts = [chunk["text"] for chunk in chunks]
    chunks_with_embedding: List[ChunkWithEmbedding] = []

    for i in range(0, len(chunk_texts), Settings.EMBEDDING_BATCH_SIZE):
        batch_texts = chunk_texts[i: i + Settings.EMBEDDING_BATCH_SIZE]
        batch_chunks = chunks[i: i + Settings.EMBEDDING_BATCH_SIZE]

        response = embedding_client.embeddings.create(
            model=Settings.EMBEDDING_MODEL_NAME,
            input=batch_texts,
            timeout=Settings.EMBEDDING_BATCH_TIMEOUT
        )
        
        # sort after index just in case batching confused order
        sorted_embeddings = sorted(response.data, key=lambda x: x.index)
        
        for embedding, chunk in zip(sorted_embeddings, batch_chunks):
            chunk_with_embedding = ChunkWithEmbedding(
                **chunk.model_dump(),
                vector=embedding.embedding
            )
            chunks_with_embedding.append(chunk_with_embedding)
    
    return chunks_with_embedding
    