import logging
from fastapi import APIRouter, Depends
from app.core.config import get_settings
from app.core import deps
from app.services.database import lesson_exists, get_all_lesson_rails_ids

from redis import Redis

logger = logging.getLogger(__name__)
router = APIRouter()
settings = get_settings()

@router.post("/exists/{lesson_id}")
def exists(
    lesson_id: int, 
    redis_connection: Redis = Depends(deps.get_redis_connection)
):
    lesson_exists_in_db = lesson_exists(lesson_id, redis_connection=redis_connection)
    
    return {
        "exists": lesson_exists_in_db
    }
    
@router.post("/list/")
def list_lessons():

    lesson_rails_ids = get_all_lesson_rails_ids()
    return {
        "lesson_rails_ids": lesson_rails_ids
    }