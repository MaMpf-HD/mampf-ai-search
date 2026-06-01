class IngestionPipelineError(Exception):
    pass

class TranscriptionError(IngestionPipelineError):
    pass

class ChunkingError(IngestionPipelineError):
    pass

class EmbeddingError(IngestionPipelineError):
    pass

class DatabaseError(IngestionPipelineError):
    pass
