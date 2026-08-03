class IngestionPipelineError(Exception):
    pass

class TranscriptionError(IngestionPipelineError):
    pass

class TranscriptUploadError(IngestionPipelineError):
    pass

class ChunkingError(IngestionPipelineError):
    pass

class DatabaseError(IngestionPipelineError):
    pass

class EmbeddingError(Exception):
    pass

class RerankingError(Exception):
    pass

class CacheMissError(Exception):
    pass
