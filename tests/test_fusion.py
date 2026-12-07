"""Tests for fusion.py — RRF and hybrid search."""

import pytest

from kit.chunking import Chunk
from kit.fusion import hybrid_search, rrf
from kit.store import Store


class TestRrf:
    """Reciprocal rank fusion unit tests."""

    def test_two_rankings_order_and_score(self):
        result = rrf([[1, 2, 3], [3, 1]])
        ids = [i for i, _ in result]
        assert ids == [1, 3, 2]
        scores = {i: s for i, s in result}
        assert scores[1] == pytest.approx(1 / 61 + 1 / 62)

    def test_single_ranking(self):
        result = rrf([[5, 6]])
        assert result[0][0] == 5
        assert result[0][1] == pytest.approx(1 / 61)
        assert result[1][0] == 6
        assert result[1][1] == pytest.approx(1 / 62)

    def test_duplicate_ids_inside_one_ranking(self):
        result = rrf([[7, 7, 8]])
        scores = {i: s for i, s in result}
        assert scores[7] == pytest.approx(1 / 61)
        assert scores[8] == pytest.approx(1 / 63)

    def test_ties_keep_first_seen_order(self):
        result = rrf([[1], [2]])
        assert result[0][0] == 1
        assert result[0][1] == pytest.approx(1 / 61)
        assert result[1][0] == 2
        assert result[1][1] == pytest.approx(1 / 61)

    def test_empty_inputs(self):
        assert rrf([]) == []
        assert rrf([[], []]) == []


class TestHybridSearch:

    @pytest.fixture
    def store(self) -> Store:
        s = Store(":memory:")
        s.add_chunks(
            [
                Chunk("Montavimo darbai 8 val.", "doc1 · p.1", "", "doc1"),
                Chunk("Paveikslai ir grafikai", "doc1 · p.2", "", "doc1"),
                Chunk("Elektros instaliacija", "doc1 · p.3", "", "doc1"),
            ],
            embeddings=[[1, 0, 0], [0, 1, 0], [0, 0, 1]],
        )
        return s

    def test_hybrid_returns_bm25_and_vector_hits(self, store):
        result = hybrid_search(store, "montavimo", query_vec=[0, 0, 1])
        ids = [i for i, _ in result]
        # BM25 matches chunk 1 (id 1) via "montavimo"; vector matches chunk 3 (id 3)
        assert 1 in ids and 3 in ids
        assert ids[0] == 1  # BM25 hit ranked first by RRF

    def test_hybrid_without_query_vec_equals_bm25_order(self, store):
        result = hybrid_search(store, "montavimo", query_vec=None)
        bm_result = [i for i, _ in store.bm25_search("montavimo", 30)]
        ids = [i for i, _ in result]
        assert ids == bm_result
