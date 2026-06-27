import logging
from typing import List

from fastapi import APIRouter, Depends
from sqlmodel import Session
from app.core.deps import get_openai_client, get_database_session
from app.core.config import get_settings
from app.models.schemas import SearchRequest, ChunkSearchResult, ChunkSentenceScores
from app.services.search import hybrid_search
from app.services.database import get_chunks
from app.services.reranking import rerank_sentences

from openai import OpenAI

logger = logging.getLogger(__name__)
settings = get_settings()
router = APIRouter()

@router.post("/search", response_model=List[ChunkSearchResult])
def search_endpoint(
    request: SearchRequest,
    openai_client: OpenAI = Depends(get_openai_client),
    db_session: Session = Depends(get_database_session)
    ):


    logger.info(f"Received search request: {request.query}")
    logger.debug(f"Received seach request has filters: {request.filters}")
    
    results = hybrid_search(
        session=db_session,
        query_text=request.query,
        embedding_client=openai_client,
        filters=request.filters,
        top_k=10,
        rrf_k=settings.SEARCH_RRF_K,
        reranking=settings.SEARCH_RERANKING
    )
    
    logger.info(f"Search request finished for request: {request.query}")
    
    return results

@router.post("/score-sentences", response_model=list[ChunkSentenceScores])
def score_sentences(
    query: str,
    chunk_ids: list[int]
):
    
    logger.info(f"Retrieved rerank request: {query}")
    
    chunks = get_chunks(chunk_ids)
    sentence_scores: list[ChunkSentenceScores] = rerank_sentences(chunks, query)
    
    logger.info(f"Sentences ranked for query: {query}")
    
    return sentence_scores
    
    