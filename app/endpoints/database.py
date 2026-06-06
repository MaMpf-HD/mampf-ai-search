import logging
from fastapi import APIRouter, Depends
from app.core.config import get_settings
from app.core import deps
from app.services.database import lecture_exists, get_all_lecture_rails_ids

from redis import Redis

logger = logging.getLogger(__name__)
router = APIRouter()
settings = get_settings()

@router.post("/exists/{lecture_id}")
def exists(
    lecture_id: int, 
    redis_connection: Redis = Depends(deps.get_redis_connection)
):
    lecture_exists_in_db = lecture_exists(lecture_id, redis_connection=redis_connection)
    
    return {
        "exists": lecture_exists_in_db
    }
    
@router.post("/list/")
def list_lectures():

    lecture_rails_ids = get_all_lecture_rails_ids()
    return {
        "lecture_rails_ids": lecture_rails_ids
    }