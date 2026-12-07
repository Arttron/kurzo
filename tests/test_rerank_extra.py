"""Tests for rel_threshold and combined threshold/rel_threshold in rerank()."""

import os
from dataclasses import dataclass
from typing import Sequence

import pytest

from kit.rerank import CrossEncoderScorer, rerank
from kit.store import StoredChunk


# ---------------------------------------------------------------------------
# Fake scorer helpers
# ---------------------------------------------------------------------------

@dataclass
class ScoreList:
    """Pre-baked scores returned in order."""
    scores: list[float]

    def score(self, query: str, texts: list[str]) -> list[float]:
        return self.scores


class FakeScorer:
    """Wraps a ScoreList so it satisfies the CrossEncoderScorer interface."""

    def __init__(self, scores: list[float]) -> None:
        self._inner = ScoreList(scores)

    def score(self, query: str, texts: list[str]) -> list[float]:
        return self._inner.score(query, texts)


def _chunks(texts: list[str]) -> list[StoredChunk]:
    return [
        StoredChunk(id=i + 1, doc="doc", source="src", heading="h", text=t)
        for i, t in enumerate(texts)
    ]


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_rel_threshold_keeps_top_two() -> None:
    """Scores [0.9, 0.5, 0.05] with rel_threshold=0.5 → keep 0.9 and 0.5."""
    chunks = _chunks(["a", "b", "c"])
    result = rerank(
        "q",
        chunks,
        FakeScorer([0.9, 0.5, 0.05]),
        rel_threshold=0.5,
    )
    assert result.reranked is True
    ids = [c.id for c, _ in result.items]
    # 0.9 * 0.5 = 0.45; 0.5 >= 0.45 ✓, 0.05 < 0.45 ✗
    assert ids == [1, 2]


def test_rel_threshold_tiny_scores() -> None:
    """Tiny scores [0.00005, 0.000016, 0.0000001] with rel_threshold=0.2 keep two largest."""
    chunks = _chunks(["a", "b", "c"])
    result = rerank(
        "q",
        chunks,
        FakeScorer([0.00005, 0.000016, 0.0000001]),
        rel_threshold=0.2,
    )
    assert result.reranked is True
    ids = [c.id for c, _ in result.items]
    # best = 0.00005; cutoff = 0.00001; 0.000016 >= 0.00001 ✓, 0.0000001 < 0.00001 ✗
    assert ids == [1, 2]


def test_threshold_and_rel_threshold_together() -> None:
    """Scores [0.9, 0.5, 0.3], threshold=0.4, rel_threshold=0.1 → keep two items."""
    chunks = _chunks(["a", "b", "c"])
    result = rerank(
        "q",
        chunks,
        FakeScorer([0.9, 0.5, 0.3]),
        threshold=0.4,
        rel_threshold=0.1,
    )
    assert result.reranked is True
    ids = [c.id for c, _ in result.items]
    # threshold 0.4 keeps [0.9, 0.5]; rel_threshold 0.1 → cutoff 0.09; 0.5 >= 0.09 ✓
    assert ids == [1, 2]


@pytest.mark.skipif(
    os.environ.get("KIT_TEST_RERANKER") != "1",
    reason="set KIT_TEST_RERANKER=1 to run the real reranker",
)
def test_real_reranker_scores() -> None:
    """Real CrossEncoder: relevance score for matching text > 0.5, unrelated < 0.1."""
    scorer = CrossEncoderScorer()
    scores = scorer.score(
        "Kokia sąskaitos suma be PVM?",
        [
            "Suma be PVM: 2 620,00 EUR. PVM 21%: 550,20 EUR.",
            "Darbuotojų atostogų tvarka.",
        ],
    )
    assert scores[0] > 0.5
    assert scores[1] < 0.1
