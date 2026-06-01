import logging

from typing import List, TYPE_CHECKING
from app.models.schemas import Chunk, ChunkWithEmbedding
from app.core.config import get_settings
from app.core.exceptions import EmbeddingError

from openai import OpenAI

logger = logging.getLogger(__name__)

settings = get_settings()

_embedding_client: OpenAI = None

def get_embedding_client() -> OpenAI:
    
    global _embedding_client
    
    if _embedding_client is None:
        _embedding_client = OpenAI(
            base_url=settings.EMBEDDING_BASE_URL,
            api_key="local"  # Dummy key for local embedder
        )
    
    return _embedding_client
    

def embed_lecture(chunks: List[Chunk]) -> List[ChunkWithEmbedding]:
    
    logger.info(f"Embedding {len(chunks)} chunks")
    
    embedding_client = get_embedding_client()
    
    chunk_texts = [chunk.text for chunk in chunks]
    chunks_with_embedding: List[ChunkWithEmbedding] = []

    for i in range(0, len(chunk_texts), settings.EMBEDDING_BATCH_SIZE):
        batch_texts = chunk_texts[i: i + settings.EMBEDDING_BATCH_SIZE]
        batch_chunks = chunks[i: i + settings.EMBEDDING_BATCH_SIZE]

        try:
            response = embedding_client.embeddings.create(
                model=settings.EMBEDDING_MODEL_NAME,
                input=batch_texts,
                timeout=settings.EMBEDDING_BATCH_TIMEOUT
            )
        except Exception as e:
            raise EmbeddingError(f"Failed to generate embeddings: {e}") from e
        
        # sort after index just in case batching confused order
        sorted_embeddings = sorted(response.data, key=lambda x: x.index)
        
        for embedding, chunk in zip(sorted_embeddings, batch_chunks):
            chunk_with_embedding = ChunkWithEmbedding(
                **chunk.model_dump(),
                vector=embedding.embedding
            )
            chunks_with_embedding.append(chunk_with_embedding)
    
    return chunks_with_embedding
    