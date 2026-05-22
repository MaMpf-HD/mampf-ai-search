from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    REDIS_HOST: str = "redis"
    REDIS_PORT: int = 6379
    
    DATABASE_URL: str = "postgresql+psycopg://mampf:mampfpassword@db:5432/mampfsearch"
    
    EMBEDDING_BASE_URL: str = "http://embedder:8001/v1"
    EMBEDDING_MODEL_NAME: str = "BAAI/bge-m3"
    EMBEDDING_DIM: int = 1024
    EMBEDDING_BATCH_SIZE: int = 250
    EMBEDDING_SINGLE_TIMEOUT: float = 10
    EMBEDDING_BATCH_TIMEOUT: float = 25
    
    WHISPER_MODEL_NAME: str = "large-v3"
    WHISPER_DEVICE: str = "cuda"
    WHISPER_BATCH_SIZE: int = 16 
    WHISPER_COMPUTE_TYPE: str = "float16"

    TRANSCRIPTION_QUEUE_NAME: str = "transcription"
    JOB_TIMEOUT_SECONDS: int = 5400 # 1.5 hours
    
    TARGET_CHUNK_SIZE: int = 400
    MAX_CHUNK_SIZE: int = 600
    OVERLAP_CHUNK_SIZE: int = 50

settings = Settings()