from __future__ import annotations

import time
import logging
from typing import Any, Callable

import httpx
from openai import OpenAI
from rq import Worker

from app.core.config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)

# Components that must be up for ingestion.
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
        # llama-server answers requests for any model name, so a wrong model
        # only shows up in the list of served models.
        served = [model.id for model in openai_client.models.list(timeout=settings.HEALTH_PROBE_TIMEOUT).data]
        if settings.EMBEDDING_MODEL_NAME not in served:
            raise RuntimeError(f"Embedder serves {served}, expected {settings.EMBEDDING_MODEL_NAME!r}")

        openai_client.embeddings.create(
            model=settings.EMBEDDING_MODEL_NAME,
            input=["health"],
            timeout=settings.HEALTH_PROBE_TIMEOUT,
        )

    return _probe(probe, service="embedder")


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
        "whisper": _check_whisper(),
    }

    if settings.DEVELOPMENT:
        capabilities = {
            "ingest": components["database"]["ok"] and components["redis"]["ok"] and components["queue"]["ok"],
        }
    else:
        capabilities = {
            "ingest": all(components[name]["ok"] for name in INGEST_COMPONENTS),
        }

    status = "ok" if capabilities["ingest"] else "down"

    return {
        "status": status,
        "capabilities": capabilities,
        "components": components,
    }