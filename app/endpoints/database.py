import logging
from fastapi import APIRouter, Depends
from app.core.config import get_settings
from app.core import deps
from app.models.schemas import InvalidateMediaRequest, SyncMediaHierarchyRequest
from app.services.database import (
    media_exists, get_all_media_rails_ids, get_media_versions,
    get_media_hierarchies, delete_media, invalidate_media,
    sync_media_hierarchy,
)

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
        "media_rails_ids": media_rails_ids,
    }

@router.post("/versions")
def list_media_versions():
    return {"media_versions": get_media_versions(),
            "media_hierarchies": get_media_hierarchies()}

@router.post("/media/{media_rails_id}/hierarchy")
def sync_media_hierarchy_endpoint(
    media_rails_id: int,
    payload: SyncMediaHierarchyRequest,
):
    updated = sync_media_hierarchy(
        media_rails_id, payload.video_version, payload.course_rails_id,
        payload.lecture_rails_id, payload.lesson_rails_id
    )
    return {"updated": updated}

@router.post("/media/{media_rails_id}/invalidate")
def invalidate_media_endpoint(
    media_rails_id: int,
    payload: InvalidateMediaRequest,
    redis_connection: Redis = Depends(deps.get_redis_connection),
):
    invalidated = invalidate_media(
        media_rails_id, payload.expected_video_version, redis_connection
    )
    return {"invalidated": invalidated}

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
