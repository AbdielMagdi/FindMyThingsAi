"""Pretrained Sentence Transformers semantic text embedding module (Member 3)."""
from __future__ import annotations

from pathlib import Path
import threading
from typing import Any

import numpy as np

from app.ml.config import get_ml_settings, resolve_device


def build_object_semantic_text(
    *,
    name: str,
    category: str = "",
    description: str | None = None,
    color: str | None = None,
    brand: str | None = None,
    tags: list[str] | None = None,
    location_path: str | None = None,
    ocr_extracted_text: str | None = None,
) -> str:
    """Build a canonical searchable text profile for an inventory object."""
    parts: list[str] = [name.strip()]
    if color:
        parts.append(f"color: {color.strip()}")
    if brand:
        parts.append(f"brand: {brand.strip()}")
    if category:
        parts.append(f"category: {category.strip()}")
    if tags:
        clean_tags = [t.strip() for t in tags if t and t.strip()]
        if clean_tags:
            parts.append(f"tags: {', '.join(clean_tags)}")
    if description:
        parts.append(description.strip())
    if location_path:
        parts.append(f"stored at: {location_path.strip()}")
    if ocr_extracted_text:
        parts.append(f"document text: {ocr_extracted_text.strip()[:500]}")
    return " | ".join(p for p in parts if p)


class SentenceTransformerEmbedder:
    """Generates L2-normalized semantic text embeddings using Sentence Transformers."""

    def __init__(
        self,
        model_name: str | None = None,
        *,
        device: str | None = None,
        eager_load: bool = False,
    ) -> None:
        settings = get_ml_settings()
        self.model_name = model_name or settings.ML_TEXT_EMBEDDING_MODEL
        self.device = resolve_device(device or settings.ML_DEVICE)
        self._model: Any = None
        self._dimension: int = 384
        self._lock = threading.RLock()
        if eager_load:
            self.load()

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    @property
    def dimension(self) -> int:
        return self._dimension

    def load(self) -> None:
        """Load pretrained SentenceTransformer weights once (thread-safe)."""
        with self._lock:
            if self._model is not None:
                return
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError as exc:
                raise RuntimeError(
                    "sentence-transformers is not installed. Run: pip install -r requirements-ml.txt"
                ) from exc

            cache_dir = Path(get_ml_settings().ML_MODELS_CACHE_DIR) / "hf"
            cache_dir.mkdir(parents=True, exist_ok=True)
            self._model = SentenceTransformer(
                self.model_name,
                device=self.device,
                cache_folder=str(cache_dir),
            )
            dim = self._model.get_sentence_embedding_dimension()
            if isinstance(dim, int) and dim > 0:
                self._dimension = dim

    def embed_text(self, text: str) -> list[float]:
        """Generate an L2-normalized semantic vector for a single string."""
        cleaned = text.strip()
        if not cleaned:
            raise ValueError("Input text for embedding cannot be empty.")
        return self.embed_texts_batch([cleaned])[0]

    def embed_texts_batch(self, texts: list[str]) -> list[list[float]]:
        """Batch-generate L2-normalized semantic vectors."""
        if not texts:
            return []
        cleaned = [t.strip() for t in texts]
        if any(not t for t in cleaned):
            raise ValueError("All input strings for text embedding must be non-empty.")

        self.load()
        with self._lock:
            embeddings = self._model.encode(
                cleaned,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
        arr = np.asarray(embeddings, dtype=np.float32)
        if arr.ndim == 1:
            arr = arr.reshape(1, -1)
        self._dimension = int(arr.shape[1])
        return arr.tolist()

    @staticmethod
    def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
        a = np.asarray(vec_a, dtype=np.float32)
        b = np.asarray(vec_b, dtype=np.float32)
        denom = float(np.linalg.norm(a) * np.linalg.norm(b))
        if denom == 0.0:
            return 0.0
        return float(np.dot(a, b) / denom)


def generate_text_embedding(
    text: str,
    *,
    embedder: SentenceTransformerEmbedder | None = None,
) -> dict[str, Any]:
    """Standalone inference function returning JSON-compatible text embedding metadata."""
    active = embedder or SentenceTransformerEmbedder()
    vector = active.embed_text(text)
    return {
        "model_name": active.model_name,
        "dimensions": len(vector),
        "embedding": vector,
    }
