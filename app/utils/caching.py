import logging
import json
import hashlib
import inspect
from pathlib import Path
from functools import wraps
from typing import Callable, Any

from app.core.config import get_settings

logger = logging.getLogger(__name__)

settings = get_settings()

def cache_during_dev(cache_dir: str | Path):
    """
    Saves output of function as file and uses precomputed that cache in future.
    """
    cache_path = Path(cache_dir)
    cache_path.mkdir(parents=True, exist_ok=True)

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            
            if not settings.DEVELOPMENT:
                return func(*args, **kwargs)

            bound_args = inspect.signature(func).bind(*args, **kwargs)
            bound_args.apply_defaults()

            args_json = json.dumps(bound_args.arguments, sort_keys=True, default=str)
            param_hash = hashlib.md5(args_json.encode('utf-8')).hexdigest()

            cache_file = cache_path / f"{func.__name__}_{param_hash}.json"

            if cache_file.exists():
                logger.info(f"[CACHE HIT] {func.__name__}")
                with open(cache_file, 'r', encoding='utf-8') as f:
                    return json.load(f)

            logger.info(f"[CACHE MISS] Executing {func.__name__}...")
            result = func(*args, **kwargs)

            with open(cache_file, 'w', encoding='utf-8') as f:
                json.dump(
                    result, 
                    f, 
                    indent=4, 
                    default=lambda x: x.model_dump() if hasattr(x, "model_dump") else str(x)
                )

            return result
        return wrapper
    return decorator