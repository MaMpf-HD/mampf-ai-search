import logging
import httpx
from typing import List
from app.core.config import get_settings
from app.core.exceptions import RerankingError 

logger = logging.getLogger(__name__)
settings = get_settings()

_reranking_client: httpx.Client | None = None

def get_reranking_client() -> httpx.Client:
    global _reranking_client
    
    if _reranking_client is None:
        _reranking_client = httpx.Client(
            base_url=settings.RERANKING_BASE_URL,
            timeout=settings.RERANKING_BATCH_TIMEOUT,
        )
        
    return _reranking_client

def score_relevance(query: str, sentences: List[str]) -> List[float]:
    logger.info(f"Computing score for {len(sentences)} sentences")
    
    client = get_reranking_client()
    scores: List[float] = []

    for i in range(0, len(sentences), settings.RERANKING_BATCH_SIZE):
        batch_sentences = sentences[i: i + settings.RERANKING_BATCH_SIZE]

        try:
            response = client.post(
                url="/score",
                json={
                    "model": settings.RERANKING_MODEL_NAME,
                    "encoding_format": "float",
                    "text_1": query,
                    "text_2": batch_sentences,
                }
            )
            if response.status_code != 200:
                logger.error(f"vLLM rejected request: {response.text}")

            response.raise_for_status() 
            
        except httpx.HTTPError as e:
            logger.error(f"Failed to generate relevance scores: {e}")
            raise RerankingError(f"Failed to score relevance: {e}") from e
        
        vllm_data = response.json()
        score_data_list = vllm_data.get("data", [])
        
        sorted_scores = sorted(score_data_list, key=lambda x: x["index"])
        
        for score_data in sorted_scores:
            scores.append(score_data["score"])

    return scores