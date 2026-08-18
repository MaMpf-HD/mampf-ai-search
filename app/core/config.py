from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache

@lru_cache
def get_settings():
    return Settings()

# All settings are overridden by .env file
class Settings(BaseSettings):
    
    DEVELOPMENT: bool = True
    OFFLINE_MODE: bool = False
    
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
    
    AUDIO_DIR: Path = "/workspace/data"
    TRANSCRIPT_STORE_DIR: Path = "/workspace/data/transcripts"
    CACHE_DIR: Path = "data/cache"
    
    TARGET_CHUNK_SIZE: int = 150
    MAX_CHUNK_SIZE: int = 350
    OVERLAP_CHUNK_SIZE: int = 150

    model_config = SettingsConfigDict(env_file="../.env")
