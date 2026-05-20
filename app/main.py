import logging

from openai import AsyncOpenAI
from redis import Redis
from rq import Queue
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from fastapi import FastAPI
from contextlib import asynccontextmanager

from app.endpoints import ingest, search
from app.core.config import settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize the AsyncOpenAI client
    app.state.openai_client = AsyncOpenAI(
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
    
    app.state.database_sessionmaker = sessionmaker(app.state.database_engine)
    
    
    yield
    
    app.state.redis_conn.close()
    await app.state.openai_client.close()

app = FastAPI(title="MaMpfsearch API", lifespan=lifespan)

app.include_router(search.router, prefix="/search", tags=["search"])
