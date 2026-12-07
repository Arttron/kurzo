"""Tests for evidence_chunks and excerpt deduplication."""

import pytest

from pathlib import Path

from kit.search import SearchIndex
from kit.service import run_reconciliation
from kit.store import Store

DEMO = Path(__file__).resolve().parent.parent / "demo"


def _fake_embed(texts):
    """Return a 2-dim vector per text — no Ollama needed."""
    return [[1.0, 0.0] for _ in texts]


class FakeScorer:
    """Score 1.0 when text contains *keyword*, else 0.0."""

    def __init__(self, keyword: str):
        self.keyword = keyword

    def score(self, _query: str, texts: list[str]) -> list[float]:
        return [1.0 if self.keyword in t else 0.0 for t in texts]


def _index_all(store: Store, idx: SearchIndex) -> None:
    for name in ("aktas_118.pdf", "saskaita_118.pdf", "uzsakymai.xlsx"):
        idx.index_file(DEMO / name)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_evidence_chunks_returns_two_chunks_one_per_source():
    """evidence_chunks(run) returns exactly 2 chunks: aktas (8 val.) and saskaita (10 val.)."""
    store = Store()
    idx = SearchIndex(store, embedder=_fake_embed)
    _index_all(store, idx)

    run = run_reconciliation(sorted(DEMO.iterdir()))
    chunks = idx.evidence_chunks(run)

    assert len(chunks) == 2

    docs = {c.doc: c for c in chunks}
    assert "aktas_118.pdf" in docs
    assert "8 val." in docs["aktas_118.pdf"].text
    assert "saskaita_118.pdf" in docs
    assert "10 val." in docs["saskaita_118.pdf"].text
    store.close()


def test_excerpts_keeps_evidence_even_when_scorer_filters():
    """Even with a scorer that only scores the invoice, the aktas chunk still appears."""
    store = Store()
    scorer = FakeScorer("SF 2026-0457")  # hits only the invoice
    idx = SearchIndex(store, embedder=_fake_embed, scorer=scorer, rel_threshold=0.2)
    _index_all(store, idx)

    run = run_reconciliation(sorted(DEMO.iterdir()))
    excerpts = idx.excerpts("Kodėl sąskaitos suma didesnė?", run)

    # Among the retrieved excerpts (after the first 3 discrepancy excerpts),
    # there must be one whose source starts with aktas and text contains "8 val."
    retrieved = excerpts[3:]
    aktas_excerpts = [
        e for e in retrieved
        if e.source.startswith("aktas_118.pdf") and "8 val." in e.text
    ]
    assert len(aktas_excerpts) >= 1
    store.close()


def test_no_duplicate_chunk_ids_in_retrieved_excerpts():
    """No chunk id appears twice among the retrieved excerpts (4..)."""
    store = Store()
    idx = SearchIndex(store, embedder=_fake_embed)
    _index_all(store, idx)

    run = run_reconciliation(sorted(DEMO.iterdir()))
    excerpts = idx.excerpts("Kodėl?", run)

    retrieved = excerpts[3:]
    # Compare (text, source) pairs for duplicates
    pairs = [(e.text, e.source) for e in retrieved]
    assert len(pairs) == len(set(pairs)), f"Duplicate excerpts found: {pairs}"
    store.close()


def test_evidence_chunks_empty_run():
    """evidence_chunks on empty run returns []."""
    store = Store()
    idx = SearchIndex(store, embedder=_fake_embed)
    chunks = idx.evidence_chunks({"results": []})
    assert chunks == []
    store.close()
