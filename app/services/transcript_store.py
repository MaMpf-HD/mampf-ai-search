from __future__ import annotations

import logging
from pathlib import Path
from typing import List, Optional, Tuple

from app.core.config import get_settings
from app.models.schemas import SingleWordSegmentSchema, TranscriptStoreData

settings = get_settings()
logger = logging.getLogger(__name__)


def _transcript_dir(media_rails_id: int) -> Path:
    return Path(settings.TRANSCRIPT_STORE_DIR) / str(media_rails_id)


def vtt_path(media_rails_id: int) -> Path:
    return _transcript_dir(media_rails_id) / "transcript.vtt"


def save_transcript(media_rails_id: int, word_segments: List[SingleWordSegmentSchema], language: str, vtt: str) -> None:
    store = _transcript_dir(media_rails_id)
    store.mkdir(parents=True, exist_ok=True)

    data = TranscriptStoreData(word_segments=word_segments, language=language)
    (store / "transcript.json").write_text(data.model_dump_json(), encoding="utf-8")
    (store / "transcript.vtt").write_text(vtt, encoding="utf-8")
    logger.info("[%d] Saved transcript store (%d words).", media_rails_id, len(word_segments))


def load_transcript(media_rails_id: int) -> Optional[Tuple[List[SingleWordSegmentSchema], str, str]]:
    store = _transcript_dir(media_rails_id)
    json_path = store / "transcript.json"
    vtt_file = store / "transcript.vtt"

    if not json_path.exists() or not vtt_file.exists():
        return None

    data = TranscriptStoreData.model_validate_json(json_path.read_text(encoding="utf-8"))
    vtt: str = vtt_file.read_text(encoding="utf-8")
    logger.info("[%d] Loaded transcript store (%d words).", media_rails_id, len(data.word_segments))
    return data.word_segments, data.language, vtt
