import whisperx

from app.services.ingest import ingest_lecture_pipeline
from app.core.config import Settings

from openai import OpenAI
from redis import Redis
from rq import Worker, Queue, Connection

# Worker script running on the whisper docker container

WHISPER_MODEL = whisperx.load_model(Settings.WHISPER_MODEL_NAME, Settings.WHISPER_DEVICE, compute_type=Settings.WHISPER_COMPUTE_TYPE)

EMBEDDING_CLIENT = OpenAI(
    base_url=Settings.EMBEDDING_BASE_URL,
    api_key="42"
)

def ingest_lecture_job(lecture_id: int, video_url: str, metadata: dict):
    return ingest_lecture_pipeline(
            lecture_id=lecture_id, 
            video_url=video_url, 
            metadata=metadata, 
            whisper_model=WHISPER_MODEL, 
            whisper_device=Settings.WHISPER_DEVICE,
            embedding_client=EMBEDDING_CLIENT,
        )

if __name__ == '__main__':
    redis_conn = Redis(host='redis', port=6379)
    with Connection(redis_conn):
        worker = Worker([Queue('transcription')])
        worker.work()