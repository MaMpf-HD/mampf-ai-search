from fastapi import APIRouter, Depends
from openai import OpenAI
from redis import Redis
from sqlalchemy.engine import Engine

from app.core.deps import get_database_engine, get_openai_client, get_redis_connection
from app.services.health import build_readiness

router = APIRouter()


@router.get("/health")
def health_check():
    return {"status": "ok"}


@router.get("/ready")
def readiness(
    openai_client: OpenAI = Depends(get_openai_client),
    redis_connection: Redis = Depends(get_redis_connection),
    database_engine: Engine = Depends(get_database_engine),
):
    return build_readiness(
        openai_client=openai_client,
        redis_connection=redis_connection,
        database_engine=database_engine,
    )