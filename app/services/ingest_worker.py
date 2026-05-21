import whisperx

from app.services.ingest import ingest_lecture_pipeline
from app.core.config import settings

from openai import OpenAI
from redis import Redis
from rq import Worker, Queue

# Worker script running on the whisper docker container

WHISPER_MODEL = whisperx.load_model(settings.WHISPER_MODEL_NAME, settings.WHISPER_DEVICE, compute_type=settings.WHISPER_COMPUTE_TYPE)

EMBEDDING_CLIENT = OpenAI(
    base_url=settings.EMBEDDING_BASE_URL,
    api_key="42"
)

def ingest_lecture_job(lecture_id: int, video_url: str, metadata: dict):
    return ingest_lecture_pipeline(
            lecture_id=lecture_id, 
            video_url=video_url, 
            metadata=metadata, 
            whisper_model=WHISPER_MODEL, 
            whisper_device=settings.WHISPER_DEVICE,
            embedding_client=EMBEDDING_CLIENT,
        )

if __name__ == '__main__':
    redis_conn = Redis(host='redis', port=6379)
    worker = Worker([Queue('transcription', connection=redis_conn)], connection=redis_conn)
    worker.work()