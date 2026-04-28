import logging

from fastapi import APIRouter, Depends
from app.core.deps import get_http_client
from app.models.schemas import SearchRequest

logger = logging.getLogger(__name__)

router = APIRouter()

@router.post("/search")
async def search_endpoint(
    request: SearchRequest,
    http_client = Depends(get_http_client)
    ):

    response = await http_client.post(
        "http://embedder:8001/v1/embeddings",
        json={"model": "BAAI/bge-m3", "input": request.query},
        timeout=10.0
    )
    
    logger.info(f"Received search request: {request.query}")
    logger.info(f"Embedding response: {response.json()}")
    
    return {"status": "success"}