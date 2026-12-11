import logging

from typing import List
from app.models.schemas import Chunk, ChunkWithEmbedding
from app.core.config import get_settings
from app.core.exceptions import EmbeddingError

from openai import OpenAI
from app.utils.caching import cached

logger = logging.getLogger(__name__)

settings = get_settings()

_embedding_client: OpenAI = None

def get_embedding_client() -> OpenAI:

    global _embedding_client
    
    if _embedding_client is None:
        _embedding_client = OpenAI(
            base_url=settings.EMBEDDING_BASE_URL,
            api_key="local",  # Dummy key for local embedder
            max_retries=1,
        )
    
    return _embedding_client
    

def embed_lesson(chunks: List[Chunk]) -> List[ChunkWithEmbedding]:
    
    logger.info(f"Embedding {len(chunks)} chunks")
    
    chunk_texts = [chunk.text for chunk in chunks]
    chunks_with_embedding: List[ChunkWithEmbedding] = []

    for i in range(0, len(chunk_texts), settings.EMBEDDING_BATCH_SIZE):
        batch_texts = chunk_texts[i: i + settings.EMBEDDING_BATCH_SIZE]
        batch_chunks = chunks[i: i + settings.EMBEDDING_BATCH_SIZE]

        sorted_embeddings = _embed_texts(settings.EMBEDDING_MODEL_NAME, tuple(batch_texts))

        for embedding, chunk in zip(sorted_embeddings, batch_chunks):
            chunk_with_embedding = ChunkWithEmbedding(
                **chunk.model_dump(),
                vector=embedding
            )
            chunks_with_embedding.append(chunk_with_embedding)

    return chunks_with_embedding


# The model is an argument so that it is part of the cache key.
@cached("embeddings")
def _embed_texts(model: str, batch_texts: tuple[str, ...]) -> list[list[float]]:
    try:
        response = get_embedding_client().embeddings.create(
            model=model,
            input=list(batch_texts),
            timeout=settings.EMBEDDING_BATCH_TIMEOUT,
        )
    except Exception as e:
        raise EmbeddingError(f"Failed to generate embeddings: {e}") from e

    return [item.embedding for item in sorted(response.data, key=lambda item: item.index)]
