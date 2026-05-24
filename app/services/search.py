import logging
from typing import List, Optional
import langdetect
from sqlalchemy import select, func
from sqlmodel import Session
from openai import OpenAI

from app.models.schemas import ChunkDB, ChunkSearchResult
from app.core.config import settings

logger = logging.getLogger(__name__)

def detect_pg_language(query_text: str) -> str:

    try:
        lang_code = langdetect.detect(query_text)
    except langdetect.lang_detect_exception.LangDetectException:
        lang_code = "simple" 
        
    mapping = {
        "en": "english",
        "de": "german",
        "fr": "french",
        "es": "spanish",
        "it": "italian",
        "nl": "dutch",
        "pt": "portuguese",
        "sv": "swedish",
        "da": "danish",
        "no": "norwegian",
        "fi": "finnish",
        "ru": "russian",
        "tr": "turkish",
    }

    return mapping.get(lang_code, "simple")

def hybrid_search(
    session: Session,
    query_text: str,
    embedding_client: OpenAI,
    top_k: int = 10,
    rrf_k: int = 60
) -> List[ChunkSearchResult]:
    
    language = detect_pg_language(query_text)
    logger.info(f"Detected language for search: {language}")

    response = embedding_client.embeddings.create(
        model=settings.EMBEDDING_MODEL_NAME,
        input=query_text,
        timeout=settings.EMBEDDING_SINGLE_TIMEOUT
    )
    
    query_vector = response.data[0].embedding
    
    # Vector Search 
    vector_distance = ChunkDB.vector.cosine_distance(query_vector)
    vector_search = (
        select(
            ChunkDB.id, 
            func.rank().over(order_by=vector_distance).label("rank")
        )
        .order_by(vector_distance)
        .limit(top_k * 2)
        .cte("vector_search")
    )

    # Full-Text Search 
    query_text_ts = func.websearch_to_tsquery(language, query_text)
    fts_rank = func.ts_rank_cd(ChunkDB.text_searchable, query_text_ts)
    
    fts_search = (
        select(
            ChunkDB.id,
            func.rank().over(order_by=fts_rank.desc()).label("rank")
        )
        .where(ChunkDB.text_searchable.op('@@')(query_text_ts))
        .order_by(fts_rank.desc())
        .limit(top_k * 2)
        .cte("fts_search")
    )

    # RFF
    v_rank_score = func.coalesce(1.0 / (rrf_k + vector_search.c.rank), 0.0)
    f_rank_score = func.coalesce(1.0 / (rrf_k + fts_search.c.rank), 0.0)
    score_col = (v_rank_score + f_rank_score).label("rrf_score")
    
    hybrid_search = (
        select(
            func.coalesce(vector_search.c.id, fts_search.c.id).label("id"),
            score_col
        )
        .select_from(
            vector_search.join(
                fts_search,
                vector_search.c.id == fts_search.c.id,
                full=True 
            )
        )
        .order_by(score_col.desc())
        .limit(top_k)
        .cte("hybrid_search")
    )

    final_query = (
        select(hybrid_search.c.rrf_score, ChunkDB)
        .join(ChunkDB, ChunkDB.id == hybrid_search.c.id)
        .order_by(hybrid_search.c.rrf_score.desc())
    )

    results = session.exec(final_query).all()

    search_results = []
    for score, chunk in results:
        search_results.append(ChunkSearchResult(chunk=chunk, score=score))

    return search_results
