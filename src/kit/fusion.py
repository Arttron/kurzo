"""Reciprocal rank fusion and hybrid search over the chunk store."""

from kit.store import Store


def rrf(rankings: list[list[int]], k: int = 60) -> list[tuple[int, float]]:
    """Reciprocal rank fusion.

    For each ranking, an id at 1-based position *r* adds ``1 / (k + r)`` to its
    score.  If an id appears more than once in the *same* ranking only its first
    position counts.

    Returns ``(id, score)`` pairs sorted by score descending.  Ties keep the
    order in which ids were first seen (scanning the rankings in order, each
    from the top).
    """
    if not rankings:
        return []

    scores: dict[int, float] = {}
    order: list[int] = []

    for ranking in rankings:
        seen: set[int] = set()
        for r, chunk_id in enumerate(ranking, start=1):
            if chunk_id in seen:
                continue
            seen.add(chunk_id)
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + r)
            if chunk_id not in order:
                order.append(chunk_id)

    if not order:
        return []

    # Stable sort by score descending; Python's sort is stable so first-seen
    # order is preserved for ties.
    return [(cid, scores[cid]) for cid in sorted(order, key=lambda c: -scores[c])]


def hybrid_search(
    store: Store,
    query: str,
    query_vec: list[float] | None = None,
    limit: int = 30,
    k: int = 60,
) -> list[tuple[int, float]]:
    """Run BM25 and (optionally) vector search, then fuse with RRF."""
    bm = [i for i, _ in store.bm25_search(query, limit)]
    vec = [i for i, _ in store.vector_search(query_vec, limit)] if query_vec is not None else []
    return rrf([r for r in (bm, vec) if r], k)[:limit]
