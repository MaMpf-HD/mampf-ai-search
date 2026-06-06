import logging
from typing import List, Tuple
import langdetect
from sqlalchemy import select, func, CTE
from sqlmodel import Session
from openai import OpenAI

from app.models.schemas import ChunkDB, DBChunkSearchResult, ChunkSearchResult, SentenceMatch, Lecture
from app.services.reranking import score_relevance
from app.core.config import get_settings

logger = logging.getLogger(__name__)

settings = get_settings()

def detect_pg_language(query_text: str) -> str:
    try:
        lang_code = langdetect.detect(query_text)
    except langdetect.lang_detect_exception.LangDetectException:
        lang_code = "simple" 
        
    mapping = {
        "en": "english", "de": "german", "fr": "french",
        "es": "spanish", "it": "italian", "nl": "dutch",
        "pt": "portuguese", "sv": "swedish", "da": "danish",
        "no": "norwegian", "fi": "finnish", "ru": "russian",
        "tr": "turkish",
    }
    return mapping.get(lang_code, "simple")


def _get_embedding(client: OpenAI, text: str) -> List[float]:
    response = client.embeddings.create(
        model=settings.EMBEDDING_MODEL_NAME,
        input=text,
        timeout=settings.EMBEDDING_SINGLE_TIMEOUT
    )
    return response.data[0].embedding


def _build_vector_search_cte(query_vector: List[float], limit: int) -> CTE:
    vector_distance = ChunkDB.vector.cosine_distance(query_vector)
    return (
        select(
            ChunkDB.id, 
            func.rank().over(order_by=vector_distance).label("rank")
        )
        .order_by(vector_distance)
        .limit(limit)
        .cte("vector_search")
    )


def _build_fts_search_cte(query_text: str, language: str, limit: int) -> CTE:
    query_text_ts = func.websearch_to_tsquery(language, query_text)
    fts_rank = func.ts_rank_cd(ChunkDB.text_searchable, query_text_ts)
    
    return (
        select(
            ChunkDB.id,
            func.rank().over(order_by=fts_rank.desc()).label("rank")
        )
        .where(ChunkDB.text_searchable.op('@@')(query_text_ts))
        .order_by(fts_rank.desc())
        .limit(limit)
        .cte("fts_search")
    )


def _build_rrf_cte(vector_cte: CTE, fts_cte: CTE, rrf_k: int, limit: int) -> CTE:
    v_rank_score = func.coalesce(1.0 / (rrf_k + vector_cte.c.rank), 0.0)
    f_rank_score = func.coalesce(1.0 / (rrf_k + fts_cte.c.rank), 0.0)
    score_col = (v_rank_score + f_rank_score).label("rrf_score")
    
    return (
        select(
            func.coalesce(vector_cte.c.id, fts_cte.c.id).label("id"),
            score_col
        )
        .select_from(
            vector_cte.join(
                fts_cte,
                vector_cte.c.id == fts_cte.c.id,
                full=True 
            )
        )
        .order_by(score_col.desc())
        .limit(limit)
        .cte("hybrid_search")
    )


def hybrid_search(
    session: Session,
    query_text: str,
    embedding_client: OpenAI,
    top_k: int = 10,
    rrf_k: int = 60
) -> List[ChunkSearchResult]:
    
    language = detect_pg_language(query_text)
    logger.info(f"Detected language for search: {language}")
    query_vector = _get_embedding(embedding_client, query_text)
    
    # retrieve more matches from full text search and vector search for more precision in rrf.
    # for example, say k = 5 and take chunk i which is place 6 in fts and place 1 in vector search. 
    # If we would have only retrieved k chunks for each individual step this match would have been lost.
    limit = top_k * 2 

    vector_cte = _build_vector_search_cte(query_vector, limit)
    fts_cte = _build_fts_search_cte(query_text, language, limit)
    rrf_cte = _build_rrf_cte(vector_cte, fts_cte, rrf_k, top_k)

    final_query = (
        select(
            rrf_cte.c.rrf_score, 
            ChunkDB.index.label("chunk_index"), 
            ChunkDB.text, 
            ChunkDB.word_segments,
            ChunkDB.word_segments, 
            Lecture.rails_id.label("lecture_rails_id")
        )
        .join(ChunkDB, ChunkDB.id == rrf_cte.c.id)
        .join(Lecture, Lecture.id == ChunkDB.lecture_id)
        .order_by(rrf_cte.c.rrf_score.desc())
    )

    results = session.exec(final_query).all()
    
    db_search_results = [
        DBChunkSearchResult(
            lecture_rails_id=r.lecture_rails_id,
            chunk_index=r.chunk_index,
            text=r.text,
            word_segments=r.word_segments,
            rrf_score=r.rrf_score
        )
        for r in results
    ]
    
    search_results: List[ChunkSearchResult] = format_results(db_search_results, query_text)
    return search_results


def format_results(
    db_chunks: List[DBChunkSearchResult], 
    query: str
) -> List[ChunkSearchResult]:
    
    formatted_results: List[ChunkSearchResult] = []
    
    for chunk in db_chunks:
        sentences = _segment_words_into_sentences(chunk.word_segments)
        
        windows = _create_sliding_windows(sentences)
        relevance_scores = score_relevance(query=query, sentences=windows)
        
        for sentence, score in zip(sentences, relevance_scores):
            sentence.rerank_score = score
        
        formatted_results.append(
            ChunkSearchResult(
                **chunk.model_dump(),
                sentences=sentences
            )
        )

    return formatted_results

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

def _create_sliding_windows(sentences: List[SentenceMatch], window_size: int = 3) -> List[str]:
    windows: List[str] = []
    half = window_size // 2
    
    for i in range(len(sentences)):
        start_idx = max(0, i - half)
        end_idx = min(len(sentences), i + half + 1)
        
        window_slice = sentences[start_idx:end_idx]
        windows.append(" ".join([s.sentence for s in window_slice]))
        
    return windows