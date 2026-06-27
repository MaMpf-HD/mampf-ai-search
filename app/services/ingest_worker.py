import logging
import sys

from app.services.ingest import ingest_media_pipeline
from app.core.config import get_settings

from openai import OpenAI
from redis import Redis
from rq import Worker, Queue

logging.basicConfig(
    stream=sys.stdout,
    level=logging.DEBUG,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

settings = get_settings()

# Worker script running on the whisper docker container

def ingest_media_job(
        media_rails_id: int,
        lecture_rails_id: int,
        course_rails_id: int,
        video_url: str,
        transcript_upload_url: str,
        metadata: dict,
        lesson_rails_id: int | None = None
):
    
    return ingest_media_pipeline(
        media_rails_id=media_rails_id,
        lecture_rails_id=lecture_rails_id,
        course_rails_id=course_rails_id,
        video_url=video_url,
        lesson_rails_id=lesson_rails_id,
        transcript_upload_url=transcript_upload_url,
        metadata=metadata
    )

if __name__ == '__main__':
    redis_conn = Redis(host='redis', port=6379)
    worker = Worker([Queue('transcription', connection=redis_conn)], connection=redis_conn)
    worker.work()