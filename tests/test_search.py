"""Tests for SearchIndex (in-memory Store, no network)."""

import threading

import pytest

from pathlib import Path

from kit.embed import EmbeddingError
from kit.search import SearchIndex
from kit.service import run_reconciliation
from kit.store import Store

DEMO = Path(__file__).resolve().parent.parent / "demo"


# ---------------------------------------------------------------------------
# Fake embedder / scorer (no network)
# ---------------------------------------------------------------------------

def _fake_embed(texts):
    """Return a 3-dim vector per text — no Ollama needed."""
    return [
        [t.lower().count("montavimo"), t.lower().count("pvm"), 1.0]
        for t in texts
    ]


class FakeScorer:
    """Score 1.0 when text contains *keyword*, else 0.0."""

    def __init__(self, keyword: str = "Montavimo"):
        self.keyword = keyword

    def score(self, _query: str, texts: list[str]) -> list[float]:
        return [1.0 if self.keyword in t else 0.0 for t in texts]


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_index_file_returns_positive_count_and_reindex_replaces():
    store = Store()
    idx = SearchIndex(store, embedder=_fake_embed)

    n = idx.index_file(DEMO / "aktas_118.pdf")
    assert n > 0
    assert store.count() == n

    # Re-indexing same file replaces — count stays the same
    n2 = idx.index_file(DEMO / "aktas_118.pdf")
    assert n2 == n
    assert store.count() == n
    store.close()


def test_retrieve_after_indexing_all_demo_files():
    store = Store()
    idx = SearchIndex(store, embedder=_fake_embed)

    for name in ("aktas_118.pdf", "saskaita_118.pdf", "uzsakymai.xlsx"):
        idx.index_file(DEMO / name)

    results = idx.retrieve("Montavimo darbai")
    assert len(results) > 0
    assert any(
        c.source.startswith("aktas_118.pdf") or c.source.startswith("saskaita_118.pdf")
        for c in results
    )
    store.close()


def test_bm25_only_fallback_when_embedder_raises():
    """An embedder that always raises EmbeddingError still lets indexing and retrieval work."""

    def bad_embed(_texts):
        raise EmbeddingError("offline")

    store = Store()
    idx = SearchIndex(store, embedder=bad_embed)

    n = idx.index_file(DEMO / "aktas_118.pdf")
    assert n > 0
    assert store.count() == n

    results = idx.retrieve("Montavimo")
    assert len(results) > 0
    store.close()


def test_scorer_filters_to_relevant_chunks():
    store = Store()
    scorer = FakeScorer("Montavimo")
    idx = SearchIndex(store, embedder=_fake_embed, scorer=scorer, rel_threshold=0.2)

    for name in ("aktas_118.pdf", "saskaita_118.pdf", "uzsakymai.xlsx"):
        idx.index_file(DEMO / name)

    results = idx.retrieve("Montavimo darbai")
    for c in results:
        assert "Montavimo" in c.text
    store.close()


def test_excerpts_starts_with_discrepancy_excerpts_and_continues_numbering():
    store = Store()
    idx = SearchIndex(store, embedder=_fake_embed)

    for name in sorted(DEMO.iterdir()):
        idx.index_file(name)

    run = run_reconciliation(sorted(DEMO.iterdir()))
    excerpts = idx.excerpts("Kodėl?", run)

    # First 3 excerpts are the discrepancy excerpts, numbered 1..3
    assert len(excerpts) >= 3
    assert excerpts[0].n == 1
    assert excerpts[1].n == 2
    assert excerpts[2].n == 3

    # Remaining excerpts (retrieved chunks) start at 4
    if len(excerpts) > 3:
        assert excerpts[3].n == 4
        for i in range(3, len(excerpts) - 1):
            assert excerpts[i + 1].n == excerpts[i].n + 1

    store.close()


def test_index_unsupported_file_raises_value_error():
    store = Store()
    idx = SearchIndex(store, embedder=_fake_embed)
    with pytest.raises(ValueError):
        idx.index_file(DEMO / "something.txt")
    store.close()
