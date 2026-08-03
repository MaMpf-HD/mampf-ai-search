from __future__ import annotations

import functools
import hashlib
import inspect
import json
from typing import Any
from pathlib import Path

from app.core.config import get_settings
from app.core.exceptions import CacheMissError

settings = get_settings()


def cached(cache_namespace: str):
    """Cache JSON-compatible results using a function's bound arguments.

    ``cache_namespace`` groups the cache files within ``CACHE_DIR``. The
    arguments of the decorated function are serialized and hashed, so each
    distinct set of inputs maps to its own cached value.
    """
    def decorator(func):
        signature = inspect.signature(func)

        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            arguments_of_function = signature.bind(*args, **kwargs).arguments
            value = read_cache(cache_namespace, arguments_of_function)
            if value is not None:
                return value
            if settings.DEVELOPMENT and settings.OFFLINE_MODE:
                raise CacheMissError(f"No offline cache entry for {cache_namespace}")

            value = func(*args, **kwargs)
            write_cache(cache_namespace, arguments_of_function, value)
            return value

        return wrapper
    return decorator


def read_cache(cache_namespace: str, cache_arguments: Any) -> Any | None:
    if not settings.DEVELOPMENT:
        return None
    cache_file = _cache_file(cache_namespace, cache_arguments)
    if not cache_file.exists():
        return None
    with cache_file.open(encoding="utf-8") as file:
        return json.load(file)


def write_cache(cache_namespace: str, cache_arguments: Any, value: Any) -> None:
    if not settings.DEVELOPMENT:
        return
    cache_file = _cache_file(cache_namespace, cache_arguments)
    with cache_file.open("w", encoding="utf-8") as file:
        json.dump(value, file, indent=2)


def _cache_file(cache_namespace: str, cache_arguments: Any) -> Path:
    encoded = json.dumps(cache_arguments, sort_keys=True, default=str)
    digest = hashlib.sha256(encoded.encode()).hexdigest()
    cache_dir = Path(settings.CACHE_DIR)
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir / f"{cache_namespace}_{digest}.json"
