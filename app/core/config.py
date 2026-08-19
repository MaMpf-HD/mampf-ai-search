from typing import Self
from pathlib import Path
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache

DEFAULT_DEV_SECRET = "development-secret-for-mampf-search-authentication-32chars"

@lru_cache
def get_settings():
    return Settings()

ROOT_DIR = Path(__file__).resolve().parents[2]

# All settings are overridden by .env file
class Settings(BaseSettings):
    
    DEVELOPMENT: bool = True
    OFFLINE_MODE: bool = False

    # Authentication shared secret (with MaMpf MAMPFSEARCH_API_SECRET)
    # Supports comma-separated secrets ("new_key,old_key") for zero-downtime rotation.
    MAMPF_API_SECRET: str = DEFAULT_DEV_SECRET
    MAMPF_API_TOKEN_TTL: int = 60
    MAMPF_API_SKEW: int = 10
    
    REDIS_HOST: str = "redis"
    REDIS_PORT: int = 6379
    LECTURE_EXISTS_TTL: int = 3600
    
    POSTGRES_USER: str  = "mampf"
    POSTGRES_PASSWORD: str = "mampfpassword"
    POSTGRES_DB: str = "mampfsearch"
    POSTGRES_PORT: str = "5432"
    POSTGRES_HOST: str = "localhost"

    @property
    def DATABASE_URL(self) -> str:
        # only load string after env file is loaded
        return f"postgresql+psycopg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
    
    EMBEDDING_BASE_URL: str = "http://localhost:8001/v1"
    EMBEDDING_MODEL_NAME: str = "BAAI/bge-m3"
    EMBEDDING_DIM: int = 1024
    EMBEDDING_BATCH_SIZE: int = 250
    EMBEDDING_SINGLE_TIMEOUT: float = 10
    EMBEDDING_BATCH_TIMEOUT: float = 25

    # Short timeout for the /ready dependency probes so a dead GPU service
    # fails the readiness check quickly instead of hanging.
    HEALTH_PROBE_TIMEOUT: float = 3.0
    
    RERANKING_BASE_URL: str = "http://localhost:8002/v1"
    RERANKING_MODEL_NAME: str = "BAAI/bge-reranker-v2-m3"
    RERANKING_BATCH_SIZE: int = 16
    RERANKING_SINGLE_TIMEOUT: float = 10
    RERANKING_BATCH_TIMEOUT: float = 25
    SEARCH_RERANKING: bool = True
    SEARCH_RERANKING_K: int = 50
    # Smoothing factor for Reciprocal Rank Fusion (RRF) to balance vector and full-text search ranks.
    # Higher K = Rewards items that appear in BOTH searches (consensus).
    # Lower K = Rewards items that are ranked very highly in AT LEAST ONE search (peak rank).
    SEARCH_RRF_K: int = 60
    
    WHISPER_MODEL_NAME: str = "large-v3"
    WHISPER_DEVICE: str = "cuda"
    WHISPER_BATCH_SIZE: int = 16 
    WHISPER_COMPUTE_TYPE: str = "float16"
    WHISPER_BASE_URL: str = "http://localhost:8003"
    WHISPER_POLL_INTERVAL: float = 2.0
    WHISPER_REQUEST_TIMEOUT: float = 60.0
    WHISPER_RESULT_TIMEOUT: float = 3600.0

    TRANSCRIPTION_QUEUE_NAME: str = "transcription"
    JOB_TIMEOUT_SECONDS: int = 3500
    
    AUDIO_DIR: Path = ROOT_DIR / "data" / "audio"
    TRANSCRIPT_STORE_DIR: Path = ROOT_DIR / "data" / "transcripts"
    CACHE_DIR: Path = ROOT_DIR / "data" / "cache"
    
    TARGET_CHUNK_SIZE: int = 150
    MAX_CHUNK_SIZE: int = 350
    OVERLAP_CHUNK_SIZE: int = 150

    model_config = SettingsConfigDict(env_file="../.env", extra="ignore")

    @model_validator(mode="after")
    def validate_security(self) -> Self:
        raw_secret = self.MAMPF_API_SECRET.strip() if self.MAMPF_API_SECRET else ""

        if not self.DEVELOPMENT:
            if not raw_secret:
                raise ValueError("MAMPF_API_SECRET must be set in production (DEVELOPMENT=False).")
            if raw_secret == DEFAULT_DEV_SECRET:
                raise ValueError(
                    "MAMPF_API_SECRET cannot use the default development secret in production (DEVELOPMENT=False). "
                    "Generate a secure random key using `openssl rand -hex 32`."
                )

        secrets = [s.strip() for s in raw_secret.split(",") if s.strip()]
        if not secrets:
            raise ValueError("MAMPF_API_SECRET must contain at least one valid secret.")

        for s in secrets:
            if len(s) < 32:
                raise ValueError(
                    f"Each secret in MAMPF_API_SECRET must be at least 32 characters long (found length {len(s)})."
                )

        return self
