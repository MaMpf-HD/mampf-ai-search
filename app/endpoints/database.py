import logging
from fastapi import APIRouter, Depends
from app.core.config import get_settings
from app.core import deps
from app.services.database import media_exists, get_all_media_rails_ids, delete_media

from redis import Redis

logger = logging.getLogger(__name__)
router = APIRouter()
settings = get_settings()

@router.post("/exists")
def exists(
    media_id: int, 
    redis_connection: Redis = Depends(deps.get_redis_connection)
):
    media_exists_in_db = media_exists(media_id, redis_connection=redis_connection)
    
    return {
        "exists": media_exists_in_db
    }
    
@router.post("/list")
def list_media():
    
    media_rails_ids = get_all_media_rails_ids()
    return {
        "media_rails_ids": media_rails_ids
    }

@router.delete("/media/{media_rails_id}")
def delete_media_endpoint(
    media_rails_id: int,
    redis_connection: Redis = Depends(deps.get_redis_connection)
):
    deleted = delete_media(media_rails_id, redis_connection=redis_connection)
    return {
        "status": "deleted",
        "media_rails_id": media_rails_id,
        "found": deleted
    }