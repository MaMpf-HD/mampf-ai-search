import logging

from redis import Redis
from rq import Queue
from sqlmodel import create_engine

from fastapi import FastAPI, Request, Depends
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager

from app.endpoints import database, health, ingest, search
from app.core.config import get_settings
from app.core.security import require_api_token
from app.core.exceptions import (
    ChunkingError,
    DatabaseError,
    EmbeddingError,
    IngestionPipelineError,
    RerankingError,
    TranscriptUploadError,
    TranscriptionError,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

for _lib in ("openai", "httpcore", "httpcore2", "httpx"):
    logging.getLogger(_lib).setLevel(logging.WARNING)

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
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

app = FastAPI(title="MaMpfsearch API", lifespan=lifespan)

_UPSTREAM_ERRORS = (
    EmbeddingError,
    RerankingError,
    IngestionPipelineError,
    TranscriptionError,
    TranscriptUploadError,
    ChunkingError,
    DatabaseError,
)


async def upstream_error_handler(request: Request, exc: Exception):
    # Ensure to always return JSON response and never raw stack trace.
    return JSONResponse(
        status_code=503,
        content={"detail": str(exc)},
    )


for _error in _UPSTREAM_ERRORS:
    app.add_exception_handler(_error, upstream_error_handler)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.error(
        "Unhandled exception while handling %s %s: %s",
        request.method,
        request.url.path,
        exc,
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )


app.include_router(health.router, tags=["health"])
app.include_router(
    search.router,
    prefix="/lesson",
    tags=["search"],
    dependencies=[Depends(require_api_token)],
)
app.include_router(
    ingest.router,
    prefix="/lesson",
    tags=["ingest"],
    dependencies=[Depends(require_api_token)],
)
app.include_router(
    database.router,
    prefix="/lesson",
    tags=["database"],
    dependencies=[Depends(require_api_token)],
)
