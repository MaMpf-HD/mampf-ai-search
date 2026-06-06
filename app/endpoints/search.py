import logging
from typing import List

from fastapi import APIRouter, Depends
from sqlmodel import Session
from app.core.deps import get_openai_client, get_database_session
from app.core.config import get_settings
from app.models.schemas import SearchRequest, ChunkSearchResult
from app.services.search import hybrid_search, detect_pg_language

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
    
    results = hybrid_search(
        session=db_session,
        query_text=request.query,
        embedding_client=openai_client,
        top_k=10
    )
    
    logger.info(f"Search request finished for request: {request.query}")
    
    return results