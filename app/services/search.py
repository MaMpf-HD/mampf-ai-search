import json
import logging
import math
import random
from pathlib import Path
from typing import List, Tuple, Optional
import langdetect
from sqlalchemy import select, func, CTE, or_, and_, false
from sqlmodel import Session
from openai import OpenAI

from app.models.schemas import ChunkDB, ChunkSearchResult, Lesson, Lecture, Media, SearchFilters
from app.services.reranking import score_relevance
from app.services.embedding import get_embedding_client
from app.core.config import get_settings
from app.core.exceptions import EmbeddingError
from app.utils.caching import cached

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


def _get_fallback_embedding() -> List[float]:
    cache_dir = Path(settings.CACHE_DIR)
    if cache_dir.exists():
        cache_files = list(cache_dir.glob("embeddings_*.json"))
        if cache_files:
            chosen_file = random.choice(cache_files)
            try:
                with chosen_file.open("r", encoding="utf-8") as f:
                    embeddings = json.load(f)
                    if embeddings and isinstance(embeddings, list):
                        return random.choice(embeddings)
            except Exception as exc:
                logger.warning("Failed to load fallback embedding from %s: %s", chosen_file, exc)

    vec = [random.uniform(-1.0, 1.0) for _ in range(settings.EMBEDDING_DIM)]
    norm = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [x / norm for x in vec]


@cached("query_embeddings")
def _get_embedding(text: str) -> List[float]:
    client = get_embedding_client()
    try:
        response = client.embeddings.create(
            model=settings.EMBEDDING_MODEL_NAME,
            input=text,
            timeout=settings.EMBEDDING_SINGLE_TIMEOUT,
        )
        return response.data[0].embedding
    except Exception as e:
        if settings.DEVELOPMENT:
            logger.warning("Query embedding failed offline for '%s', using random cached fallback: %s", text, e)
            return _get_fallback_embedding()
        raise EmbeddingError(f"Failed to generate query embedding: {e}") from e


def _apply_db_filters(query, filters: SearchFilters):
    query = query.join(Media, Media.id == ChunkDB.media_id)
    
    if filters.whitelist_lecture_ids is not None:
        if len(filters.whitelist_lecture_ids) == 0:
            return query.where(false())
        query = query.join(Lecture, Lecture.id == Media.lecture_id, isouter=True)
        query = query.where(Lecture.rails_id.in_(filters.whitelist_lecture_ids))
        
    if filters.whitelist_lesson_ids is not None:
        if len(filters.whitelist_lesson_ids) == 0:
            return query.where(false())
        query = query.join(Lesson, Lesson.id == Media.lesson_id, isouter=True)
        query = query.where(Lesson.rails_id.in_(filters.whitelist_lesson_ids))
        
    if filters.whitelist_media_ids is not None:
        if len(filters.whitelist_media_ids) == 0:
            return query.where(false())
        query = query.where(Media.rails_id.in_(filters.whitelist_media_ids))
        
    if filters.exclude_media_ids is not None and len(filters.exclude_media_ids) > 0:
        query = query.where(Media.rails_id.not_in(filters.exclude_media_ids))
        
    return query


def _build_vector_search_cte(query_vector: List[float], limit: int, filters: SearchFilters) -> CTE:
    vector_distance = ChunkDB.vector.cosine_distance(query_vector)
    query = select(
        ChunkDB.id, 
        func.rank().over(order_by=vector_distance).label("rank")
    )
    
    query = _apply_db_filters(query, filters)
        
    return (
        query
        .order_by(vector_distance)
        .limit(limit)
        .cte("vector_search")
    )


def _build_fts_search_cte(query_text: str, language: str, limit: int, filters: SearchFilters) -> CTE:
    query_text_ts = func.websearch_to_tsquery(language, query_text)
    fts_rank = func.ts_rank_cd(ChunkDB.text_searchable, query_text_ts)
    
    query = select(
        ChunkDB.id,
        func.rank().over(order_by=fts_rank.desc()).label("rank")
    ).where(ChunkDB.text_searchable.op('@@')(query_text_ts))
    
    query = _apply_db_filters(query, filters)
        
    return (
        query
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

def _rerank_search_results(
    results: List[ChunkSearchResult], 
    query_text: str, 
    top_k: int
) -> List[ChunkSearchResult]:
    if not results:
        return []
        
    texts = [r.text for r in results]
    scores = score_relevance(query=query_text, sentences=texts)
    
    for r, score in zip(results, scores):
        r.rerank_score = score
        
    results.sort(key=lambda x: x.rerank_score, reverse=True)
    return results[:top_k]


def hybrid_search(
    session: Session,
    query_text: str,
    filters: SearchFilters,
    top_k: int,
    rrf_k: int,
    reranking: bool
) -> List[ChunkSearchResult]:
    
    whitelists = [
        filters.whitelist_lecture_ids,
        filters.whitelist_lesson_ids,
        filters.whitelist_media_ids,
    ]

    # Block search if no whitelist was provided at all (all are None)
    if all(wl is None for wl in whitelists):
        logger.warning("Search request blocked, because no whitelist was provided.")
        return []
        
    # If any specified whitelist is explicitly empty ([]), nothing can match -> return empty results
    if any(wl is not None and len(wl) == 0 for wl in whitelists):
        logger.info("Search request returned empty because an empty whitelist was provided.")
        return []
        
    language = detect_pg_language(query_text)
    logger.info(f"Detected language for search: {language}")
    query_vector = _get_embedding(query_text)
    
    # retrieve more matches from full text search and vector search for more precision in rrf.
    # for example, say k = 5 and take chunk i which is place 6 in fts and place 1 in vector search. 
    # If we would have only retrieved k chunks for each individual step this match would have been lost.

    retrieval_k = settings.SEARCH_RERANKING_K if reranking else top_k
    limit = retrieval_k * 2 

    vector_cte = _build_vector_search_cte(query_vector, limit, filters)
    fts_cte = _build_fts_search_cte(query_text, language, limit, filters)
    rrf_cte = _build_rrf_cte(vector_cte, fts_cte, rrf_k, retrieval_k)

    final_query = (
        select(
            rrf_cte.c.rrf_score, 
            ChunkDB.id,
            ChunkDB.index.label("chunk_index"), 
            ChunkDB.text, 
            Media.rails_id.label("media_rails_id"),
            ChunkDB.start,
            ChunkDB.end,
        )
        .join(ChunkDB, ChunkDB.id == rrf_cte.c.id)
        .join(Media, Media.id == ChunkDB.media_id)
        .order_by(rrf_cte.c.rrf_score.desc())
    )

    results = session.exec(final_query).all()
    
    search_results = [
        ChunkSearchResult(
            chunk_id=r.id,
            media_rails_id=r.media_rails_id,
            start_time=r.start,
            end_time=r.end,
            chunk_index=r.chunk_index,
            text=r.text,
            rrf_score=r.rrf_score
        )
        for r in results
    ]
    
    if reranking:
        search_results = _rerank_search_results(search_results, query_text, top_k)
    
    return search_results
