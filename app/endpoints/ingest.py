import logging
from rq import Queue, Retry

from fastapi import APIRouter, Depends
from app.core import deps
from app.core.config import get_settings
from app.services.ingest_worker import ingest_media_job
from app.utils.urls import to_container_url

logger = logging.getLogger(__name__)
router = APIRouter()
settings = get_settings()

@router.post("/ingest")
def ingest_media(
    media_rails_id: int, 
    course_rails_id: int,
    video_url: str,
    transcript_upload_url: str,
    lecture_rails_id: int | None = None,
    lesson_rails_id: int | None = None,
    q: Queue = Depends(deps.get_transcription_queue),
):
    
    logger.info(
        f"Received ingest request: media_id={media_rails_id}, "
        f"lesson_id={lesson_rails_id}, "
        f"lecture_rails_id={lecture_rails_id}, "
        f"course_rails_id={course_rails_id}, "
        f"video_url={video_url.split('?')[0]}, "
        f"transcript_upload_url={transcript_upload_url.split('?')[0]}"
    )
    
    video_url = to_container_url(video_url)
    transcript_upload_url = to_container_url(transcript_upload_url)

    job = q.enqueue(
        ingest_media_job, 
        media_rails_id, 
        course_rails_id,
        video_url,
        transcript_upload_url,
        {}, # other metadata
        lecture_rails_id,
        lesson_rails_id,
        job_timeout=settings.JOB_TIMEOUT_SECONDS,
        retry=Retry(max=2, interval=[30, 120])
    )
    
    return {
        "status": "queued",
        "job_id": job.id
    }
