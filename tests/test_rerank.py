"""Tests for kit.rerank — no torch, no downloads."""

import sys

import pytest

from kit.rerank import RerankResult, rerank
from kit.store import StoredChunk


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

class FakeScorer:
    """Returns pre-set scores regardless of query/texts."""

    def __init__(self, scores):
        self.scores = scores

    def score(self, query, texts):
        return self.scores


class RaisingScorer:
    """Always raises on .score()."""

    def score(self, query, texts):
        raise RuntimeError("model unavailable")


class WrongLengthScorer:
    """Returns fewer scores than texts."""

    def score(self, query, texts):
        return [0.9]  # only 1 score no matter what


def _chunk(id_, text):
    return StoredChunk(id=id_, doc="doc", source="src", heading="h", text=text)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestRerankOrders:
    """(a) A fake scorer returning [0.1, 0.9, 0.5] reorders three chunks
    to ids [2, 3, 1] (ids 1..3 in input order) with reranked True."""

    def test_reorders_by_score_desc(self):
        chunks = [_chunk(1, "a"), _chunk(2, "b"), _chunk(3, "c")]
        result = rerank("q", chunks, FakeScorer([0.1, 0.9, 0.5]))
        assert result.reranked is True
        assert [c.id for c, _ in result.items] == [2, 3, 1]


class TestTopK:
    """(b) top_k=2 returns only 2 items."""

    def test_top_k_limits(self):
        chunks = [_chunk(1, "a"), _chunk(2, "b"), _chunk(3, "c")]
        result = rerank("q", chunks, FakeScorer([0.1, 0.9, 0.5]), top_k=2)
        assert len(result.items) == 2
        assert [c.id for c, _ in result.items] == [2, 3]


class TestThreshold:
    """(c) threshold=0.4 drops the 0.1 item."""

    def test_threshold_drops_low(self):
        chunks = [_chunk(1, "a"), _chunk(2, "b"), _chunk(3, "c")]
        result = rerank("q", chunks, FakeScorer([0.1, 0.9, 0.5]), threshold=0.4)
        assert result.reranked is True
        assert [c.id for c, _ in result.items] == [2, 3]


class TestThresholdAllDropped:
    """(d) threshold above every score returns items == [] and reranked True."""

    def test_no_answer_case(self):
        chunks = [_chunk(1, "a"), _chunk(2, "b")]
        result = rerank("q", chunks, FakeScorer([0.1, 0.2]), threshold=0.9)
        assert result.items == []
        assert result.reranked is True


class TestScorerRaises:
    """(e) A scorer that raises RuntimeError returns the first top_k
    candidates in input order with scores None and reranked False."""

    def test_fallback_on_error(self):
        chunks = [_chunk(1, "a"), _chunk(2, "b"), _chunk(3, "c")]
        result = rerank("q", chunks, RaisingScorer(), top_k=2)
        assert result.reranked is False
        assert [c.id for c, _ in result.items] == [1, 2]
        assert all(s is None for _, s in result.items)


class TestWrongScoreCount:
    """(f) A scorer returning the wrong number of scores falls back the same way."""

    def test_fallback_on_length_mismatch(self):
        chunks = [_chunk(1, "a"), _chunk(2, "b"), _chunk(3, "c")]
        result = rerank("q", chunks, WrongLengthScorer(), top_k=2)
        assert result.reranked is False
        assert [c.id for c, _ in result.items] == [1, 2]
        assert all(s is None for _, s in result.items)


class TestMaxCandidates:
    """(g) 40 candidates: the scorer receives only 30 texts."""

    def test_capped_at_max_candidates(self):
        chunks = [_chunk(i, f"text-{i}") for i in range(1, 41)]
        calls = []

        class TrackingScorer:
            def score(self, query, texts):
                calls.append(len(texts))
                return [0.5] * len(texts)

        rerank("q", chunks, TrackingScorer())
        assert calls == [30]


class TestEmptyCandidates:
    """(h) empty candidates return items [] and the scorer is not called."""

    def test_empty(self):
        calls = []

        class TrackingScorer:
            def score(self, query, texts):
                calls.append(True)
                return []

        result = rerank("q", [], TrackingScorer())
        assert result.items == []
        assert calls == []


class TestNoTorchImport:
    """(i) Importing kit.rerank does not import torch."""

    def test_import_does_not_load_torch(self):
        if "torch" in sys.modules:
            pytest.skip("torch already loaded — cannot test lazy import")

        # Fresh import
        import importlib

        importlib.import_module("kit.rerank")
        assert "torch" not in sys.modules, "kit.rerank should not import torch at module level"
