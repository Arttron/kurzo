"""Search across several knowledge bases (registry from kit.kbs)."""
from kit.chat import Excerpt, discrepancy_excerpts
from kit.kbs import RECONCILE_ID


def multi_retrieve(registry, kb_ids, question):
    """Retrieve chunks from multiple knowledge bases.

    Returns (kb_id, chunk) pairs in the prescribed order.
    """
    # Deduplicate while preserving order; drop unknown ids
    seen = set()
    valid = []
    for kb_id in kb_ids:
        if kb_id not in seen and registry.get(kb_id) is not None:
            seen.add(kb_id)
            valid.append(kb_id)

    if not valid:
        return []

    # Retrieve from each KB
    kb_chunks: list[tuple[str, list]] = []
    for kb_id in valid:
        chunks = registry.index(kb_id).retrieve(question)
        kb_chunks.append((kb_id, chunks))

    # Single KB: return directly (no rescoring)
    if len(valid) == 1:
        return [(valid[0], c) for c in kb_chunks[0][1]]

    # Flatten to pairs
    pairs: list[tuple[str, object]] = []
    for kb_id, chunks in kb_chunks:
        for c in chunks:
            pairs.append((kb_id, c))

    # Rescore if scorer available
    if registry.scorer is not None:
        scores = registry.scorer.score(question, [c.text for _, c in pairs])
        # Tagged sort: sort by score descending (stable)
        tagged = list(zip(scores, pairs))
        tagged.sort(key=lambda t: t[0], reverse=True)
        pairs = [p for _, p in tagged]
    else:
        # Round-robin interleaving
        interleaved: list[tuple[str, object]] = []
        max_len = max(len(ch) for _, ch in kb_chunks)
        for idx in range(max_len):
            for kb_id, chunks in kb_chunks:
                if idx < len(chunks):
                    interleaved.append((kb_id, chunks[idx]))
        pairs = interleaved

    # Cap at max top_k across valid KBs
    cap = max(registry.get(kb_id)["top_k"] for kb_id in valid)
    return pairs[:cap]


def multi_excerpts(registry, kb_ids, question, run=None):
    """Build numbered excerpts across multiple knowledge bases.

    Discrepancy excerpts (if *run* given) come first, followed by
    evidence chunks from the reconcile KB, then retrieved chunks.
    """
    # Discrepancy excerpts
    ex: list[Excerpt] = discrepancy_excerpts(run) if run is not None else []

    # Evidence chunks from reconcile KB
    evidence: list[tuple[str, object]] = []
    if run is not None and registry.get(RECONCILE_ID) is not None:
        evidence = [(RECONCILE_ID, c) for c in registry.index(RECONCILE_ID).evidence_chunks(run)]

    # Retrieved chunks (deduplicate against evidence by chunk.id)
    # chunk ids are per KB, so dedupe by (kb_id, chunk id)
    evidence_keys = {(k, c.id) for k, c in evidence}
    pairs = multi_retrieve(registry, kb_ids, question)
    pairs = [(kb_id, c) for kb_id, c in pairs if (kb_id, c.id) not in evidence_keys]

    # Cache KB names
    names: dict[str, str] = {}
    n = len(ex) + 1

    # Add evidence chunks
    for kb_id, chunk in evidence:
        if kb_id not in names:
            names[kb_id] = registry.get(kb_id)["name"]
        ex.append(Excerpt(n, f"{names[kb_id]} · {chunk.source}", chunk.text))
        n += 1

    # Add retrieved chunks
    for kb_id, chunk in pairs:
        if kb_id not in names:
            names[kb_id] = registry.get(kb_id)["name"]
        ex.append(Excerpt(n, f"{names[kb_id]} · {chunk.source}", chunk.text))
        n += 1

    return ex
