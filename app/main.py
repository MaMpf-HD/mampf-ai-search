import logging

from openai import OpenAI
from redis import Redis
from rq import Queue
from sqlmodel import create_engine

from fastapi import FastAPI
from contextlib import asynccontextmanager

from app.endpoints import database, ingest, search
from app.core.config import get_settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize the AsyncOpenAI client
    app.state.openai_client = OpenAI(
        base_url=settings.EMBEDDING_BASE_URL,
        api_key="local"  # Dummy key for local embedder
    )
    
    app.state.redis_conn = Redis(host=settings.REDIS_HOST, port=settings.REDIS_PORT)
    
    app.state.transcription_queue = Queue(
            settings.TRANSCRIPTION_QUEUE_NAME,
            connection=app.state.redis_conn,
            default_timeout=settings.JOB_TIMEOUT_SECONDS
            )
    
    app.state.database_engine = create_engine(
        url=settings.DATABASE_URL,
        echo=True
    )
    
    yield
    
    app.state.redis_conn.close()
    app.state.openai_client.close()

app = FastAPI(title="MaMpfsearch API", lifespan=lifespan)

@app.get("/health")
def health_check():
    return {"status": "ok"}

app.include_router(search.router, prefix="/lecture", tags=["search"])
app.include_router(ingest.router, prefix="/lecture", tags=["ingest"])
app.include_router(database.router, prefix="/lecture", tags=["database"])
