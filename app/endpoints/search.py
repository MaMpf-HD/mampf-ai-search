import logging

from fastapi import APIRouter, Depends
from app.core.deps import get_openai_client
from app.core.config import settings
from app.models.schemas import SearchRequest

from openai import AsyncOpenAI

logger = logging.getLogger(__name__)

router = APIRouter()

@router.post("/search")
async def search_endpoint(
    request: SearchRequest,
    openai_client: AsyncOpenAI = Depends(get_openai_client)
    ):

    response = await openai_client.embeddings.create(
        model=settings.EMBEDDING_MODEL_NAME,
        input=request.query,
        timeout=settings.EMBEDDING_SINGLE_TIMEOUT
    )
    
    logger.info(f"Received search request: {request.query}")
    logger.info(f"Embedding response: {response.data}")
    
    return {"status": "success"}