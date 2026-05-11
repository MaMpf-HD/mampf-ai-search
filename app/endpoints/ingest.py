import logging
from rq import Queue

from fastapi import APIRouter, Depends
from app.core.deps import get_transcription_queue
from app.core.config import settings
from app.services.ingest_worker import ingest_lecture_job

logger = logging.getLogger(__name__)
router = APIRouter()

@router.post("/api/v1/ingest/{lecture_id}")
async def ingest_lecture(
    lecture_id: int, 
    video_url: str,
    q: Queue = Depends(get_transcription_queue)
):
    
    job = q.enqueue(
        ingest_lecture_job, 
        lecture_id, 
        video_url, 
        {}, # other metadata
        job_timeout=settings.JOB_TIMEOUT_SECONDS
    )
    
    return {
        "status": "queued",
        "job_id": job.get_id()
    }