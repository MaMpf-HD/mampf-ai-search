from __future__ import annotations

import time
import logging
from typing import Any, Callable

import httpx
from openai import OpenAI
from rq import Worker

from app.core.config import get_settings
from app.services.reranking import get_reranking_client

settings = get_settings()
logger = logging.getLogger(__name__)

# Components that must be up for each capability.
# whisper + an RQ worker are required for ingestion.
SEARCH_COMPONENTS = ("database", "redis", "embedder", "reranker")
INGEST_COMPONENTS = ("database", "redis", "queue", "whisper", "embedder")


def _elapsed_ms(start: float) -> float:
    return round((time.perf_counter() - start) * 1000, 1)


def _probe(fn: Callable[[], Any], service: str) -> dict[str, Any]:
    start = time.perf_counter()
    try:
        fn()
        logger.debug("Health probe succeeded in %.1f ms for %s", _elapsed_ms(start), service)
        return {"ok": True, "latency_ms": _elapsed_ms(start)}
    except Exception as exc:
        logger.warning("Health probe failed in %.1f ms for %s: %s", _elapsed_ms(start), service, exc)
        return {"ok": False, "error": str(exc), "latency_ms": _elapsed_ms(start)}


def _check_database(engine) -> dict[str, Any]:
    def probe():
        with engine.connect() as connection:
            connection.exec_driver_sql("SELECT 1")

    return _probe(probe, service="database")


def _check_redis(redis_connection) -> dict[str, Any]:
    return _probe(redis_connection.ping, service="redis")


def _check_queue(redis_connection) -> dict[str, Any]:
    start = time.perf_counter()
    try:
        worker_count = Worker.count(connection=redis_connection)
        if worker_count == 0:
            return {
                "ok": False,
                "worker_count": 0,
                "error": "No RQ worker is running",
                "latency_ms": _elapsed_ms(start),
            }
        return {"ok": True, "worker_count": worker_count, "latency_ms": _elapsed_ms(start)}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "latency_ms": _elapsed_ms(start)}


def _check_embedder(openai_client: OpenAI) -> dict[str, Any]:
    def probe():
        openai_client.embeddings.create(
            model=settings.EMBEDDING_MODEL_NAME,
            input=["health"],
            timeout=settings.HEALTH_PROBE_TIMEOUT,
        )

    return _probe(probe, service="embedder")


def _check_reranker() -> dict[str, Any]:
    def probe():
        response = get_reranking_client().post(
            "/score",
            json={
                "model": settings.RERANKING_MODEL_NAME,
                "encoding_format": "float",
                "text_1": "health",
                "text_2": ["health"],
            },
            timeout=settings.HEALTH_PROBE_TIMEOUT,
        )
        response.raise_for_status()

    return _probe(probe, service="reranker")


def _check_whisper() -> dict[str, Any]:
    def probe():
        response = httpx.get(
            f"{settings.WHISPER_BASE_URL.rstrip('/')}/health",
            timeout=settings.HEALTH_PROBE_TIMEOUT,
        )
        response.raise_for_status()

    return _probe(probe, service="whisper")


def build_readiness(
    *,
    openai_client: OpenAI,
    redis_connection,
    database_engine,
) -> dict[str, Any]:
    components = {
        "database": _check_database(database_engine),
        "redis": _check_redis(redis_connection),
        "queue": _check_queue(redis_connection),
        "embedder": _check_embedder(openai_client),
        "reranker": _check_reranker(),
        "whisper": _check_whisper(),
    }

    if settings.DEVELOPMENT:
        capabilities = {
            "search": components["database"]["ok"] and components["redis"]["ok"],
            "ingest": components["database"]["ok"] and components["redis"]["ok"] and components["queue"]["ok"],
        }
    else:
        capabilities = {
            "search": all(components[name]["ok"] for name in SEARCH_COMPONENTS),
            "ingest": all(components[name]["ok"] for name in INGEST_COMPONENTS),
        }

    if capabilities["search"] and capabilities["ingest"]:
        status = "ok"
    elif capabilities["search"] or capabilities["ingest"]:
        status = "degraded"
    else:
        status = "down"

    return {
        "status": status,
        "capabilities": capabilities,
        "components": components,
    }