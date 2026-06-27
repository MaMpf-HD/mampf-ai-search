import logging
from rq import Queue

from fastapi import APIRouter, Depends
from app.core import deps
from app.core.config import get_settings
from app.services.ingest_worker import ingest_media_job

logger = logging.getLogger(__name__)
router = APIRouter()
settings = get_settings()

@router.post("/ingest")
def ingest_media(
    media_rails_id: int, 
    lecture_rails_id: int,
    course_rails_id: int,
    video_url: str,
    transcript_upload_url: str,
    lesson_rails_id: int | None = None,
    q: Queue = Depends(deps.get_transcription_queue),

):
    
    logger.info(
        f"Received ingest request: media_id={media_rails_id}, "
        f"lesson_id={lesson_rails_id}, "
        f"lecture_rails_id={lecture_rails_id}, "
        f"course_rails_id={course_rails_id}, "
        f"video_url={video_url},"
        f"transcript_upload_url={transcript_upload_url}"
    )
    
    # TODO: Find a way to remove development code from production: Maybe just use host.docker.internal in MaMpf for local development?
    if settings.DEVELOPMENT:
        dev_host = "host.docker.internal" 
        
        video_url = video_url.replace("localhost", f"{dev_host}") \
                             .replace("127.0.0.1", f"{dev_host}")
        
        transcript_upload_url = transcript_upload_url.replace("localhost", f"{dev_host}")

        
        logger.debug(f"Adjusted video_url in development mode: {video_url}")
    
    job = q.enqueue(
        ingest_media_job, 
        media_rails_id, 
        lecture_rails_id,
        course_rails_id,
        video_url,
        transcript_upload_url,
        {}, # other metadata
        lesson_rails_id,
        job_timeout=settings.JOB_TIMEOUT_SECONDS
    )
    
    return {
        "status": "queued",
        "job_id": job.id
    }