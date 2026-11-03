import logging
from rq import Queue
from rq.job import JobStatus

from fastapi import APIRouter, Depends
from app.core import deps
from app.core.config import get_settings
from app.models.schemas import IngestMediaRequest
from app.services.ingest_worker import ingest_job_failure, ingest_media_job
from app.utils.urls import to_container_url

logger = logging.getLogger(__name__)
router = APIRouter()
settings = get_settings()

@router.post("/ingest")
def ingest_media(
    payload: IngestMediaRequest,
    q: Queue = Depends(deps.get_transcription_queue),
):
    
    logger.info(
        f"Received ingest request: media_id={payload.media_rails_id}, "
        f"lesson_id={payload.lesson_rails_id}, "
        f"lecture_rails_id={payload.lecture_rails_id}, "
        f"course_rails_id={payload.course_rails_id}, "
        f"video_version={payload.video_version}, "
        f"video_url={payload.video_url.split('?')[0]}, "
        f"transcript_upload_url={payload.transcript_upload_url.split('?')[0]}"
    )

    video_url = to_container_url(payload.video_url)
    transcript_upload_url = to_container_url(payload.transcript_upload_url)
    transcription_failed_url = (
        to_container_url(payload.transcription_failed_url)
        if payload.transcription_failed_url is not None
        else None
    )

    job_id = f"ingest-{payload.media_rails_id}-{payload.video_version}"
    with q.connection.lock(f"enqueue-{job_id}", timeout=30):
        job = q.fetch_job(job_id)
        status = job.get_status(refresh=True) if job is not None else None
        if job is not None and status not in {JobStatus.QUEUED, JobStatus.STARTED}:
            # Only a queued or running job blocks a new dispatch. Anything else
            # is kept to check up to that point.
            logger.info(f"Replacing job {job_id} with status={status}")
            job.delete()
            job = None

        if job is None:
            job = q.enqueue(
                ingest_media_job,
                payload.media_rails_id,
                payload.course_rails_id,
                video_url,
                transcript_upload_url,
                {},  # other metadata
                payload.video_version,
                payload.lecture_rails_id,
                payload.lesson_rails_id,
                job_id=job_id,
                unique=True,
                result_ttl=0,
                job_timeout=settings.JOB_TIMEOUT_SECONDS,
                meta={"transcription_failed_url": transcription_failed_url},
                on_failure=ingest_job_failure,
            )
        else:
            logger.warning(
                f"Not enqueuing: job {job_id} already exists with "
                f"status={status}, enqueued_at={job.enqueued_at}"
            )

    return {
        "status": "queued",
        "job_id": job.id
    }
