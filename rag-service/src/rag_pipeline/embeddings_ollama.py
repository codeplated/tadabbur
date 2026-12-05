from __future__ import annotations

import logging
import time
from typing import List

import requests

from .config import Settings

logger = logging.getLogger(__name__)


class EmbeddingError(RuntimeError):
    """The embedding model could not be reached or returned something unexpected."""


def _embed(settings: Settings, inputs: List[str], timeout: int) -> List[List[float]]:
    """Send texts to Ollama's /api/embed endpoint and return one vector per text."""
    url = settings.ollama_host.rstrip("/") + "/api/embed"
    model = settings.embedding_model
    try:
        resp = requests.post(url, json={"model": model, "input": inputs}, timeout=timeout)
    except requests.RequestException as exc:
        raise EmbeddingError(f"Ollama is not reachable at {settings.ollama_host}. Is it running?") from exc
    if resp.status_code == 404:
        raise EmbeddingError(f"Embedding model '{model}' is not available. Run: ollama pull {model}")
    resp.raise_for_status()

    data = resp.json()
    vectors = data.get("embeddings") or data.get("data")
    if vectors is None or len(vectors) != len(inputs):
        raise EmbeddingError(f"Unexpected embeddings response for {len(inputs)} inputs: {str(data)[:200]}")
    if vectors and len(vectors[0]) != settings.embedding_dim:
        raise EmbeddingError(
            f"Model '{model}' returns {len(vectors[0])}-dimensional vectors "
            f"but EMBEDDING_DIM is {settings.embedding_dim}."
        )
    return [list(v) for v in vectors]


def embed_texts(settings: Settings, texts: List[str], batch_size: int = 32) -> List[List[float]]:
    """Embed many texts, a batch per request. Returns one vector per text, in order."""
    vectors: List[List[float]] = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        start = time.time()
        vectors.extend(_embed(settings, batch, timeout=600))
        logger.info("Embedded batch %d with %d texts in %.2fs", i // batch_size + 1, len(batch), time.time() - start)
    return vectors


def embed_query(settings: Settings, query: str) -> List[float]:
    """Embed a single query string. Returns one embedding vector."""
    return _embed(settings, [query], timeout=120)[0]
