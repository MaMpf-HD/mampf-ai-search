"""
Reranker with sentence scores (MaMpf-HD/mampf-reranker-sentences).

Important security disclaimer:
This service has no authentication. Bind it to 127.0.0.1 or the private
overlay only, as the whisper server.
"""

from __future__ import annotations

import threading

import torch
from fastapi import FastAPI
from transformers import AutoModelForTokenClassification, AutoTokenizer

from app.core.config import get_settings
from app.models.reranking import RerankedChunk, RerankRequest, RerankResponse
from app.utils.sentence_scores import mean_per_sentence

settings = get_settings()
app = FastAPI(
    title="MaMpfSearch reranker",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

MAX_TOKENS = 1024  # the model was trained on at most 1024 tokens per pair
CHUNK, KEEP = 0, 1

# Only local files, only safetensors: a request cannot make the server load
# anything else, and loading the weights cannot run code.
tokenizer = AutoTokenizer.from_pretrained(settings.RERANKING_MODEL_PATH, local_files_only=True)
model = AutoModelForTokenClassification.from_pretrained(
    settings.RERANKING_MODEL_PATH,
    local_files_only=True,
    use_safetensors=True,
).to(settings.RERANKING_DEVICE).eval()
if model.config.id2label != {CHUNK: "chunk", KEEP: "keep"}:
    raise RuntimeError(
        f"{settings.RERANKING_MODEL_PATH} is not a reranker with sentence scores "
        f"(id2label {model.config.id2label})"
    )
# One forward pass at a time: concurrent requests wait instead of competing
# for the GPU.
model_lock = threading.Lock()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/rerank")
def rerank(request: RerankRequest) -> RerankResponse:
    results: list[RerankedChunk] = []
    size = settings.RERANKING_BATCH_SIZE
    for start in range(0, len(request.chunks), size):
        results.extend(_score(request.query, request.chunks[start:start + size]))
    return RerankResponse(results=results)


def _score(query: str, chunks: list[list[str]]) -> list[RerankedChunk]:
    # Sentences joined by single spaces, as in training, so that every token of
    # the chunk belongs to exactly one sentence.
    texts = [" ".join(sentences) for sentences in chunks]
    encoded = tokenizer(
        [query] * len(texts),
        texts,
        truncation="only_second",
        max_length=MAX_TOKENS,
        padding=True,
        return_offsets_mapping=True,
        return_tensors="pt",
    )
    offsets = encoded.pop("offset_mapping").tolist()
    with model_lock, torch.inference_mode():
        logits = model(**encoded.to(model.device)).logits.float().cpu()

    return [
        RerankedChunk(
            score=logits[row, 0, CHUNK].item(),
            keep=mean_per_sentence(
                sentences, encoded.sequence_ids(row), offsets[row], logits[row, :, KEEP].tolist()
            ),
        )
        for row, sentences in enumerate(chunks)
    ]
