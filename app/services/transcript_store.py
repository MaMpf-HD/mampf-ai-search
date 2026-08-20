from __future__ import annotations

import logging
import shutil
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


def delete_transcript(media_rails_id: int) -> bool:
    if not isinstance(media_rails_id, int) or media_rails_id <= 0:
        logger.warning("Invalid media_rails_id %r for transcript deletion.", media_rails_id)
        return False

    base_dir = Path(settings.TRANSCRIPT_STORE_DIR).resolve()
    store = _transcript_dir(media_rails_id).resolve()

    # Safety guard: ensure store is strictly a subdirectory of base_dir and not base_dir itself
    if not store.is_relative_to(base_dir) or store == base_dir:
        logger.error("Refusing to delete unsafe transcript directory path: %s", store)
        return False

    # Safety guard: verify the directory name is purely numeric and matches media_rails_id
    if not store.name.isdigit() or int(store.name) != media_rails_id:
        logger.error("Refusing to delete non-numeric or mismatched transcript folder name: %s", store.name)
        return False

    if store.is_dir():
        shutil.rmtree(store, ignore_errors=True)
        logger.info("[%d] Deleted transcript store files.", media_rails_id)
        return True
    return False



