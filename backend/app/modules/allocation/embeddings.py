import hashlib
import math
from typing import Protocol


class EmbeddingProvider(Protocol):
    def embed(self, text: str) -> list[float]: ...


class SentenceTransformerProvider:
    """Lazy-loaded local sentence-transformers embedding provider."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        self.model_name = model_name
        self._model: object | None = None

    def embed(self, text: str) -> list[float]:
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name)
        vec = self._model.encode(text, normalize_embeddings=True)  # type: ignore[attr-defined]
        return [float(x) for x in vec.tolist()]


class MockEmbeddingProvider:
    """Deterministic lightweight 384-d unit vector for unit & CI tests."""

    def embed(self, text: str) -> list[float]:
        digest = hashlib.sha256(text.lower().strip().encode("utf-8")).digest()
        raw = [((digest[i % len(digest)] / 255.0) * 2.0 - 1.0) for i in range(384)]
        norm = math.sqrt(sum(x * x for x in raw)) or 1.0
        return [x / norm for x in raw]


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
