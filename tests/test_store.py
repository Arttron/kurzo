"""Tests for kit.store — SQLite chunk store with FTS5 and vector search."""

import pytest

from kit.chunking import Chunk
from kit.store import Store


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def store():
    s = Store(":memory:")
    yield s
    s.close()


# The three Lithuanian heading chunks used across tests
SAMPLE_CHUNKS = [
    Chunk(
        text="Montavimo darbai buvo atlikti pagal sutartį.",
        source="sąskaita.pdf · p.1",
        heading="Sąskaita faktūra už montavimo darbus",
        doc="sąskaita.pdf",
    ),
    Chunk(
        text="Medžiagos pristatytos laiku.",
        source="sutartis.pdf · p.2",
        heading="Medžiagų pristatymo sutartis",
        doc="sutartis.pdf",
    ),
    Chunk(
        text="Atlikti darbai patikrinti ir priimti.",
        source="aktas.pdf · p.1",
        heading="Atliktų darbų aktas",
        doc="aktas.pdf",
    ),
]


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestAddAndCount:
    def test_add_three_chunks(self, store: Store):
        store.add_chunks(SAMPLE_CHUNKS)
        assert store.count() == 3


class TestBm25Search:
    def test_montavimo_darbus_returns_first_chunk(self, store: Store):
        ids = store.add_chunks(SAMPLE_CHUNKS)
        results = store.bm25_search("montavimo darbus")
        assert results[0][0] == ids[0]

    def test_diacritics_insensitive(self, store: Store):
        """Query 'saskaita' (no diacritics) should still match 'Sąskaita'."""
        ids = store.add_chunks(SAMPLE_CHUNKS)
        results = store.bm25_search("saskaita")
        assert results[0][0] == ids[0]

    def test_special_characters_no_raise(self, store: Store):
        """Query with FTS5 special characters should not raise and returns a list."""
        store.add_chunks(SAMPLE_CHUNKS)
        results = store.bm25_search('darbų" OR (')
        assert isinstance(results, list)

    def test_empty_query(self, store: Store):
        store.add_chunks(SAMPLE_CHUNKS)
        assert store.bm25_search("") == []


class TestVectorSearch:
    def test_cosine_similarity_order(self, store: Store):
        embeddings = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
        ids = store.add_chunks(SAMPLE_CHUNKS, embeddings=embeddings)
        results = store.vector_search([0.9, 0.1, 0.0])
        assert results[0][0] == ids[0]
        assert results[0][1] > results[1][1]

    def test_no_embeddings_returns_empty(self, store: Store):
        store.add_chunks(SAMPLE_CHUNKS)
        assert store.vector_search([1.0, 0.0, 0.0]) == []


class TestGet:
    def test_order_preserved(self, store: Store):
        ids = store.add_chunks(SAMPLE_CHUNKS)
        stored = store.get([ids[2], ids[0]])
        assert len(stored) == 2
        assert stored[0].id == ids[2]
        assert stored[1].id == ids[0]

    def test_skip_unknown_ids(self, store: Store):
        ids = store.add_chunks(SAMPLE_CHUNKS)
        stored = store.get([ids[0], 9999])
        assert len(stored) == 1
        assert stored[0].id == ids[0]


class TestDeleteDoc:
    def test_removes_from_count_and_search(self, store: Store):
        store.add_chunks(SAMPLE_CHUNKS)
        deleted = store.delete_doc("aktas.pdf")
        assert deleted == 1
        assert store.count() == 2
        results = store.bm25_search("Atliktų darbų aktas")
        assert len(results) == 0


class TestAddChunksValidation:
    def test_mismatched_embeddings_raises(self, store: Store):
        with pytest.raises(ValueError):
            store.add_chunks(SAMPLE_CHUNKS, embeddings=[[1.0, 0.0, 0.0]])
