# src/kit/embed.py
"""Embedding helpers for Ollama's /api/embed endpoint."""

import json
import urllib.error
import urllib.request
from typing import List

from kit.config import get_settings

EMBED_MODEL = "bge-m3"


class EmbeddingError(RuntimeError):
    """Raised when the embedding service is unreachable or returns bad data."""


def embed(
    texts: List[str],
    model: str = EMBED_MODEL,
    url: str | None = None,
    batch_size: int = 32,
    timeout: float = 120.0,
) -> List[List[float]]:
    if not texts:
        return []

    base = url or get_settings().ollama_url
    endpoint = f"{base}/api/embed"

    result: List[List[float]] = []

    for start in range(0, len(texts), batch_size):
        batch = texts[start : start + batch_size]
        body = json.dumps({"model": model, "input": batch}).encode()
        req = urllib.request.Request(
            endpoint, data=body, headers={"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:  # type: ignore[arg-type]
                data = json.loads(resp.read().decode())
            embeddings = data["embeddings"]
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise EmbeddingError(f"{endpoint}: {exc}") from exc
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            raise EmbeddingError(f"{endpoint}: bad response: {exc}") from exc

        if len(embeddings) != len(batch):
            raise EmbeddingError(
                f"expected {len(batch)} embeddings but got {len(embeddings)}"
            )

        result.extend(embeddings)

    return result


def embed_one(text: str, **kwargs) -> List[float]:
    return embed([text], **kwargs)[0]
