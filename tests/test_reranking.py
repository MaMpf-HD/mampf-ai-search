import pytest
from pydantic import ValidationError

from app.models.reranking import RerankRequest
from app.utils.sentence_scores import mean_per_sentence

# "Ab cd. Ef." as the chunk: sentence 0 spans 0-6, the space is 6, sentence 1 spans 7-10.
SENTENCES = ["Ab cd.", "Ef."]


def test_mean_per_sentence_averages_chunk_tokens_only():
    # <s> query </s> </s> chunk tokens </s> <pad>
    sequence_ids = [None, 0, None, None, 1, 1, 1, None, None]
    offsets = [(0, 0), (0, 3), (0, 0), (0, 0), (0, 2), (3, 6), (7, 10), (0, 0), (0, 0)]
    values = [9.0, 9.0, 9.0, 9.0, 1.0, 3.0, 5.0, 9.0, 9.0]

    assert mean_per_sentence(SENTENCES, sequence_ids, offsets, values) == [2.0, 5.0]


def test_token_starting_at_the_space_belongs_to_the_next_sentence():
    sequence_ids = [1, 1]
    offsets = [(0, 6), (6, 10)]

    assert mean_per_sentence(SENTENCES, sequence_ids, offsets, [1.0, 4.0]) == [1.0, 4.0]


def test_sentence_cut_off_by_truncation_gets_none():
    sequence_ids = [None, 0, None, None, 1, None]
    offsets = [(0, 0), (0, 3), (0, 0), (0, 0), (0, 2), (0, 0)]
    values = [0.0, 0.0, 0.0, 0.0, -1.5, 0.0]

    assert mean_per_sentence(SENTENCES, sequence_ids, offsets, values) == [-1.5, None]


def test_request_rejects_an_empty_chunk():
    with pytest.raises(ValidationError):
        RerankRequest(query="Satz von Rolle", chunks=[[]])


def test_request_rejects_too_many_chunks():
    with pytest.raises(ValidationError):
        RerankRequest(query="Satz von Rolle", chunks=[["Ein Satz."]] * 101)
