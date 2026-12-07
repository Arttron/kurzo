"""Cross-encoder reranking for retrieved chunks."""

from dataclasses import dataclass

from kit.store import StoredChunk

RERANK_MODEL = "BAAI/bge-reranker-v2-m3"
MAX_CANDIDATES = 30


class CrossEncoderScorer:
    """Lazily loads a sentence-transformers CrossEncoder for pairwise scoring."""

    def __init__(
        self,
        model_name: str = RERANK_MODEL,
        device: str | None = None,
        max_length: int = 512,
    ) -> None:
        self.model_name = model_name
        self.device = device
        self.max_length = max_length
        self._model = None  # type: ignore[assignment]

    def _load(self):
        if self._model is None:
            import torch
            from sentence_transformers import CrossEncoder

            device = (
                self.device
                or ("mps" if torch.backends.mps.is_available() else "cpu")
            )
            self._model = CrossEncoder(
                self.model_name, device=device, max_length=self.max_length
            )
        return self._model

    def score(self, query: str, texts: list[str]) -> list[float]:
        if not texts:
            return []
        model = self._load()
        return [float(s) for s in model.predict([(query, t) for t in texts], batch_size=16)]


@dataclass
class RerankResult:
    items: list[tuple[StoredChunk, float | None]]
    reranked: bool


def rerank(
    query: str,
    candidates: list[StoredChunk],
    scorer: CrossEncoderScorer,
    top_k: int = 6,
    threshold: float | None = None,
    rel_threshold: float | None = None,
) -> RerankResult:
    candidates = candidates[:MAX_CANDIDATES]
    if not candidates:
        return RerankResult([], True)

    try:
        scores = scorer.score(query, [c.text for c in candidates])
    except Exception:
        return RerankResult(
            [(c, None) for c in candidates[:top_k]],
            False,
        )

    if len(scores) != len(candidates):
        return RerankResult(
            [(c, None) for c in candidates[:top_k]],
            False,
        )

    paired = list(zip(candidates, scores))
    paired.sort(key=lambda p: p[1], reverse=True)

    if threshold is not None:
        paired = [(c, s) for c, s in paired if s >= threshold]

    # Keep only items scoring at least rel_threshold times the best score.
    if rel_threshold is not None and paired:
        best = paired[0][1]
        paired = [(c, s) for c, s in paired if s >= best * rel_threshold]

    return RerankResult(paired[:top_k], True)
