import logging
import sys

from app.services.ingest import ingest_media_pipeline
from app.services.whisper import notify_transcription_failed
from app.core.config import get_settings
from app.core.exceptions import IngestionPipelineError, EmbeddingError

from redis import Redis
from rq import Worker, Queue

logging.basicConfig(
    stream=sys.stdout,
    level=logging.DEBUG,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

for _lib in ("openai", "httpcore", "httpcore2", "httpx", "urllib3", "sqlalchemy", "sqlalchemy.engine"):
    logging.getLogger(_lib).setLevel(logging.WARNING)

logging.getLogger('sqlalchemy.engine.Engine').disabled = True

settings = get_settings()


def ingest_job_failure(job, connection, exc_type, exc_value, traceback):
    """Notify MaMpf after RQ has exhausted all retries for an ingest job."""
    if job.should_retry:
        return

    failed_url = job.meta.get("transcription_failed_url")
    if not failed_url:
        return

    try:
        notify_transcription_failed(failed_url, str(exc_value))
    except Exception:
        logger.exception("Failed to notify MaMpf about failed job %s", job.id)

# Worker script running in the local CPU-only worker container.

def ingest_media_job(
        media_rails_id: int,
        course_rails_id: int,
        video_url: str,
        transcript_upload_url: str,
        metadata: dict,
        video_version: str,
        lecture_rails_id: int | None = None,
        lesson_rails_id: int | None = None
):

    logger.info(f"Starting ingest_media_job for media_rails_id={media_rails_id}, lecture_rails_id={lecture_rails_id}, course_rails_id={course_rails_id}, lesson_rails_id={lesson_rails_id}, video_version={video_version}")
    
    try:
        return ingest_media_pipeline(
            media_rails_id=media_rails_id,
            lecture_rails_id=lecture_rails_id,
            course_rails_id=course_rails_id,
            video_url=video_url,
            lesson_rails_id=lesson_rails_id,
            transcript_upload_url=transcript_upload_url,
            metadata=metadata,
            video_version=video_version
        )
    except (IngestionPipelineError, EmbeddingError):
        raise

if __name__ == '__main__':
    redis_conn = Redis(host=settings.REDIS_HOST, port=settings.REDIS_PORT)
    worker = Worker(
        [Queue(settings.TRANSCRIPTION_QUEUE_NAME, connection=redis_conn)],
        connection=redis_conn,
    )
    worker.work()
