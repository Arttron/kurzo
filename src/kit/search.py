"""Search index that combines chunk storage, hybrid search and reranking."""

import threading
from pathlib import Path

from kit.chat import Excerpt
from kit.embed import EmbeddingError, embed
from kit.fusion import hybrid_search
from kit.importer import extract_chunks
from kit.rerank import rerank
from kit.store import Store, StoredChunk


class SearchIndex:
    """Index and retrieve document chunks via hybrid (BM25 + vector) search."""

    def __init__(
        self,
        store: Store,
        embedder=None,
        scorer=None,
        top_k: int = 6,
        rel_threshold: float = 0.2,
    ):
        self.store = store
        self.embedder = embedder if embedder is not None else embed
        self.scorer = scorer
        self.top_k = top_k
        self.rel_threshold = rel_threshold
        self._lock = threading.Lock()

    def index_file(self, path: str | Path) -> int:
        """Index a single file.  Returns the number of chunks stored."""
        p = Path(path)
        chunks = extract_chunks(p)
        embeddings = None
        if chunks:
            # Embed outside the lock so a slow Ollama call does not block searches.
            try:
                embeddings = self.embedder([c.text for c in chunks])
            except EmbeddingError:
                embeddings = None  # BM25-only fallback
        with self._lock:
            self.store.delete_doc(p.name)
            if not chunks:
                return 0
            self.store.add_chunks(chunks, embeddings)
            return len(chunks)

    def retrieve(self, question: str) -> list[StoredChunk]:
        """Retrieve the most relevant stored chunks for *question*."""
        try:
            qvec = self.embedder([question])[0]
        except EmbeddingError:
            qvec = None

        with self._lock:
            ids = [i for i, _ in hybrid_search(self.store, question, qvec, limit=30)]
            candidates = self.store.get(ids)

        if not candidates:
            return []

        if self.scorer is None:
            return candidates[: self.top_k]

        result = rerank(
            question, candidates, self.scorer,
            top_k=self.top_k, rel_threshold=self.rel_threshold,
        )
        return [c for c, _ in result.items]

    def excerpts(self, question: str, run: dict | None = None) -> list[Excerpt]:
        """Build numbered excerpts: discrepancy excerpts first, then retrieved chunks."""
        ex = []
        if run is not None:
            from kit.chat import discrepancy_excerpts

            ex = discrepancy_excerpts(run)

        n = len(ex) + 1
        for chunk in self.retrieve(question):
            ex.append(Excerpt(n, chunk.source, chunk.text))
            n += 1
        return ex
