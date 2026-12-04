"""Checks the reranker server against the model card's reference code.

Run on the model host, in the server's venv, while the server is running:

    PYTHONPATH=. python scripts/check_reranker_server.py <model folder> [http://127.0.0.1:8002]

The reference scores each pair alone, without padding, exactly as the model
card does. The server gets all chunks in one padded batch. Matching scores
show that batching and the sentence mapping don't change the results.
"""

from __future__ import annotations

import bisect
import json
import sys
import urllib.request

import torch
from transformers import AutoModelForTokenClassification, AutoTokenizer

TOLERANCE = 0.01
CHUNK, KEEP = 0, 1
QUERY = "Was besagt der Satz von Rolle?"
CHUNKS = [
    [
        "Gut, dann machen wir weiter.",
        "Der Satz von Rolle sagt: ist f stetig auf [a, b], differenzierbar auf (a, b) "
        "und f(a) = f(b), dann gibt es ein ξ mit f'(ξ) = 0.",
        "Das ist ein Spezialfall des Mittelwertsatzes.",
    ],
    ["Sei Lambda aus K.", "Ein Vektor v ungleich Null heißt Eigenvektor von Phi zum Eigenwert Lambda."],
    [
        "Wenn A aus O(n) ist, dann ist die Determinante von A plus oder minus 1.",
        "Denn A transponiert mal A ist die Einheitsmatrix.",
        "Und die Determinante ist multiplikativ.",
        "Also ist das Quadrat der Determinante gleich 1.",
    ],
]


def reference(tokenizer, model, query: str, sentences: list[str]) -> tuple[float, list[float]]:
    """The model card's score(), unchanged apart from the device."""
    text = " ".join(sentences)
    ends, position = [], 0
    for sentence in sentences:
        position += len(sentence)
        ends.append(position)
        position += 1
    encoded = tokenizer(query, text, return_offsets_mapping=True, return_tensors="pt")
    offsets = encoded.pop("offset_mapping")[0].tolist()
    with torch.no_grad():
        logits = model(**encoded).logits[0]
    keep = [[] for _ in sentences]
    for token, (segment, (begin, end)) in enumerate(zip(encoded.sequence_ids(0), offsets)):
        if segment == 1 and begin < end:
            keep[bisect.bisect_right(ends, begin)].append(logits[token, KEEP].item())
    return logits[0, CHUNK].item(), [sum(k) / len(k) for k in keep]


def main() -> int:
    model_dir = sys.argv[1]
    url = (sys.argv[2] if len(sys.argv) > 2 else "http://127.0.0.1:8002").rstrip("/")

    tokenizer = AutoTokenizer.from_pretrained(model_dir, local_files_only=True)
    model = AutoModelForTokenClassification.from_pretrained(
        model_dir, local_files_only=True, use_safetensors=True
    ).eval()

    body = json.dumps({"query": QUERY, "chunks": CHUNKS}).encode()
    request = urllib.request.Request(
        f"{url}/rerank", data=body, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        results = json.load(response)["results"]

    worst = 0.0
    for sentences, served in zip(CHUNKS, results, strict=True):
        score, keep = reference(tokenizer, model, QUERY, sentences)
        diffs = [abs(score - served["score"])]
        diffs += [abs(want - got) for want, got in zip(keep, served["keep"], strict=True)]
        worst = max(worst, *diffs)
        print(f"score {served['score']:+.3f} (reference {score:+.3f}), "
              f"keep {[round(k, 2) for k in served['keep']]}")
    print(f"Largest difference: {worst:.5f} ({'OK' if worst <= TOLERANCE else 'FAILED'})")
    return 0 if worst <= TOLERANCE else 1


if __name__ == "__main__":
    sys.exit(main())
