import logging
import httpx
from typing import List
from app.core.config import get_settings
from app.core.exceptions import RerankingError 
from app.models.schemas import SentenceMatch, ChunkDB, ChunkSentenceScores

logger = logging.getLogger(__name__)
settings = get_settings()

_reranking_client: httpx.Client | None = None

def get_reranking_client() -> httpx.Client:
    global _reranking_client
    
    if _reranking_client is None:
        _reranking_client = httpx.Client(
            base_url=settings.RERANKING_BASE_URL,
            timeout=settings.RERANKING_BATCH_TIMEOUT,
        )
        
    return _reranking_client

def score_relevance(query: str, sentences: List[str]) -> List[float]:
    logger.info(f"Computing score for {len(sentences)} sentences")
    
    client = get_reranking_client()
    scores: List[float] = []

    for i in range(0, len(sentences), settings.RERANKING_BATCH_SIZE):
        batch_sentences = sentences[i: i + settings.RERANKING_BATCH_SIZE]

        try:
            response = client.post(
                url="/score",
                json={
                    "model": settings.RERANKING_MODEL_NAME,
                    "encoding_format": "float",
                    "text_1": query,
                    "text_2": batch_sentences,
                }
            )
            if response.status_code != 200:
                logger.error(f"vLLM rejected request: {response.text}")

            response.raise_for_status() 
            
        except httpx.HTTPError as e:
            logger.error(f"Failed to generate relevance scores: {e}")
            raise RerankingError(f"Failed to score relevance: {e}") from e
        
        vllm_data = response.json()
        score_data_list = vllm_data.get("data", [])
        
        sorted_scores = sorted(score_data_list, key=lambda x: x["index"])
        
        for score_data in sorted_scores:
            scores.append(score_data["score"])

    return scores

def rerank_sentences(
        chunks: List[ChunkDB],
        query: str,
) -> List[ChunkSentenceScores]:

    chunks_with_sentence_scores: List[ChunkSentenceScores] = [] 
    
    for chunk in chunks:
        sentences = _segment_words_into_sentences(chunk.word_segments)
        windows = _create_sliding_windows(sentences)

        relevance_scores = score_relevance(query=query, sentences=windows)
        
        for sentence, score in zip(sentences, relevance_scores):
            sentence.rerank_score = score
        
        chunks_with_sentence_scores.append(
            ChunkSentenceScores(sentences=sentences)
        )
        
    return chunks_with_sentence_scores

def _create_sliding_windows(sentences: List[SentenceMatch], window_size: int = 3) -> List[str]:
    windows: List[str] = []
    half = window_size // 2
    
    for i in range(len(sentences)):
        start_idx = max(0, i - half)
        end_idx = min(len(sentences), i + half + 1)
        
        window_slice = sentences[start_idx:end_idx]
        windows.append(" ".join([s.sentence for s in window_slice]))
        
    return windows

def _segment_words_into_sentences(word_segments: list) -> List[SentenceMatch]:

    sentences: List[SentenceMatch] = []
    current_sentence_words: List[str] = []
    start_time = None
    
    total_words = len(word_segments)

    for i, word_segment in enumerate(word_segments):
        word = word_segment.get("word", "")
        current_sentence_words.append(word)
        
        if start_time is None: 
            start_time = word_segment.get("start", 0.0)

        is_punctuation = word.endswith((".", "!", "?"))
        is_last_word = (i == total_words - 1)

        if not (is_punctuation or is_last_word):
            continue

        sentences.append(
            SentenceMatch(
                sentence=" ".join(current_sentence_words).strip(), 
                start=start_time, 
                end=word_segment.get("end", 0.0)
            )
        )
        current_sentence_words = []
        start_time = None

    return sentences