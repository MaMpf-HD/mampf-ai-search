import bisect
from collections.abc import Sequence


def mean_per_sentence(
    sentences: Sequence[str],
    sequence_ids: Sequence[int | None],
    offsets: Sequence[tuple[int, int]],
    values: Sequence[float],
) -> list[float | None]:
    """The mean of a per-token value over each sentence's tokens.

    The chunk is the second segment of a query–chunk pair encoding, with its
    sentences joined by single spaces, as the reranker was trained. A token
    belongs to the sentence its first character falls in. Tokens of the query,
    special tokens and padding are skipped. A sentence without tokens, because
    truncation cut it off, gets None.
    """
    ends, position = [], 0
    for sentence in sentences:
        position += len(sentence)
        ends.append(position)
        position += 1  # the space between sentences

    sums = [0.0] * len(sentences)
    counts = [0] * len(sentences)
    for segment, (begin, end), value in zip(sequence_ids, offsets, values):
        if segment == 1 and begin < end:
            index = bisect.bisect_right(ends, begin)
            sums[index] += value
            counts[index] += 1
    return [total / count if count else None for total, count in zip(sums, counts)]
