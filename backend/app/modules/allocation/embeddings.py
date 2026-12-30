import hashlib
import math
import os
from functools import lru_cache
from threading import Lock
from typing import Protocol


class EmbeddingProvider(Protocol):
    def embed(self, text: str) -> list[float]: ...


class SentenceTransformerProvider:
    """Lazy-loaded local sentence-transformers embedding provider."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        self.model_name = model_name
        self._model: object | None = None
        self._lock = Lock()

    def embed(self, text: str) -> list[float]:
        with self._lock:
            if self._model is None:
                from sentence_transformers import SentenceTransformer

                self._model = SentenceTransformer(
                    self.model_name, local_files_only=True
                )
            vec = self._model.encode(text, normalize_embeddings=True)  # type: ignore[attr-defined]
        if len(vec) != 384:
            raise ValueError("The skill model must produce 384-dimensional vectors.")
        return [float(x) for x in vec.tolist()]


@lru_cache(maxsize=1)
def configured_embedder() -> EmbeddingProvider | None:
    path = os.getenv("SKILL_MODEL_PATH")
    return SentenceTransformerProvider(path) if path else None


class MockEmbeddingProvider:
    """Deterministic lightweight 384-d unit vector for unit & CI tests."""

    def embed(self, text: str) -> list[float]:
        digest = hashlib.sha256(text.lower().strip().encode("utf-8")).digest()
        raw = [((digest[i % len(digest)] / 255.0) * 2.0 - 1.0) for i in range(384)]
        norm = math.sqrt(sum(x * x for x in raw)) or 1.0
        return [x / norm for x in raw]


def is_legacy_embedding(vector: list[float]) -> bool:
    # The previous placeholder repeated its 32 values to fill 384 dimensions.
    return len(vector) == 384 and all(
        vector[i] == vector[i % 32] for i in range(32, 384)
    )


def cosine_similarity_normalized(
    v1: list[float] | None, v2: list[float] | None
) -> float | None:
    if not v1 or not v2 or len(v1) != len(v2):
        return None
    dot = sum(a * b for a, b in zip(v1, v2, strict=True))
    n1 = math.sqrt(sum(a * a for a in v1))
    n2 = math.sqrt(sum(b * b for b in v2))
    if n1 == 0.0 or n2 == 0.0:
        return None
    cos = max(-1.0, min(1.0, dot / (n1 * n2)))
    return (cos + 1.0) / 2.0
