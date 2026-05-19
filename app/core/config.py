from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    REDIS_HOST: str = "redis"
    REDIS_PORT: int = 6379
    
    DATABASE_URL = "postgresql+psycopg://admin:password@localhost:5432/graphrag"
    
    EMBEDDING_BASE_URL: str = "http://embedder:8001/v1"
    EMBEDDING_MODEL_NAME: str = "BAAI/bge-m3"
    EMBEDDING_BATCH_SIZE: int = 250
    EMBEDDING_SINGLE_TIMEOUT: float = 10
    EMBEDDING_BATCH_TIMEOUT: float = 25
    
    WHISPER_MODEL_NAME = "large-v3"
    WHISPER_DEVICE = "cuda"
    WHISPER_BATCH_SIZE = 16 
    WHISPER_COMPUTE_TYPE = "float16"

    TRANSCRIPTION_QUEUE_NAME: str = "transcription"
    JOB_TIMEOUT_SECONDS: int = 5400 # 1.5 hours
    
    TARGET_CHUNK_SIZE = 400
    MAX_CHUNK_SIZE = 600
    OVERLAP_CHUNK_SIZE = 50

settings = Settings()