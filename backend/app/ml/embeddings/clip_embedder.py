"""Pretrained CLIP image & cross-modal text embedding module (Member 3)."""
from __future__ import annotations

from pathlib import Path
import threading
from typing import Any

import numpy as np
from PIL import Image

from app.ml.config import get_ml_settings, resolve_device
from app.ml.detection.crop_utils import load_pil_image


def _l2_normalize(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=-1, keepdims=True)
    norms = np.where(norms == 0.0, 1.0, norms)
    return (vectors / norms).astype(np.float32)


def _extract_feature_tensor(output: Any) -> Any:
    """Safely extract the embedding tensor across HuggingFace Transformers versions."""
    if hasattr(output, "image_embeds") and output.image_embeds is not None:
        return output.image_embeds
    if hasattr(output, "text_embeds") and output.text_embeds is not None:
        return output.text_embeds
    if hasattr(output, "pooler_output") and output.pooler_output is not None:
        return output.pooler_output
    return output


class CLIPEmbedder:
    """Generates L2-normalized CLIP embeddings for both images and cross-modal text queries."""

    def __init__(
        self,
        model_name: str | None = None,
        *,
        device: str | None = None,
        eager_load: bool = False,
    ) -> None:
        settings = get_ml_settings()
        self.model_name = model_name or settings.ML_CLIP_MODEL
        self.device = resolve_device(device or settings.ML_DEVICE)
        self._model: Any = None
        self._processor: Any = None
        self._dimension: int = 512
        self._lock = threading.RLock()
        if eager_load:
            self.load()

    @property
    def is_loaded(self) -> bool:
        return self._model is not None and self._processor is not None

    @property
    def dimension(self) -> int:
        return self._dimension

    def load(self) -> None:
        """Load pretrained CLIP model & processor once (thread-safe)."""
        with self._lock:
            if self.is_loaded:
                return
            try:
                import torch  # noqa: F401
                from transformers import CLIPModel, CLIPProcessor
            except ImportError as exc:
                raise RuntimeError(
                    "transformers and torch are required for CLIP embeddings. "
                    "Run: pip install -r requirements-ml.txt"
                ) from exc

            cache_dir = Path(get_ml_settings().ML_MODELS_CACHE_DIR) / "hf"
            cache_dir.mkdir(parents=True, exist_ok=True)
            self._processor = CLIPProcessor.from_pretrained(
                self.model_name, cache_dir=str(cache_dir)
            )
            self._model = CLIPModel.from_pretrained(
                self.model_name, cache_dir=str(cache_dir)
            )
            self._model.to(self.device)
            self._model.eval()
            proj_dim = getattr(self._model.config, "projection_dim", None)
            if isinstance(proj_dim, int) and proj_dim > 0:
                self._dimension = proj_dim

    def embed_image(self, image_bytes: bytes | Image.Image | str | Path) -> list[float]:
        """Generate a normalized CLIP vector for a single image."""
        return self.embed_images_batch([image_bytes])[0]

    def embed_images_batch(
        self, images: list[bytes | Image.Image | str | Path]
    ) -> list[list[float]]:
        """Generate L2-normalized CLIP vectors for a batch of images."""
        if not images:
            return []

        pil_images: list[Image.Image] = []
        for item in images:
            if isinstance(item, (str, Path)):
                pil_images.append(load_pil_image(Path(item).read_bytes()))
            else:
                pil_images.append(load_pil_image(item))

        self.load()
        import torch

        with self._lock:
            inputs = self._processor(images=pil_images, return_tensors="pt")
            pixel_values = inputs["pixel_values"].to(self.device)
            with torch.no_grad():
                features = _extract_feature_tensor(
                    self._model.get_image_features(pixel_values=pixel_values)
                )
            arr = features.detach().cpu().numpy().astype(np.float32)

        normalized = _l2_normalize(arr)
        self._dimension = int(normalized.shape[1])
        return normalized.tolist()

    def embed_text_for_image(self, text: str) -> list[float]:
        """Encode a natural-language query into CLIP's shared image-text vector space."""
        cleaned = text.strip()
        if not cleaned:
            raise ValueError("Text query for CLIP text-to-image embedding cannot be empty.")
        return self.embed_texts_for_image_batch([cleaned])[0]

    def embed_texts_for_image_batch(self, texts: list[str]) -> list[list[float]]:
        """Batch-encode text strings into CLIP's shared visual-semantic vector space."""
        if not texts:
            return []
        cleaned = [t.strip() for t in texts]
        if any(not t for t in cleaned):
            raise ValueError("All text entries for CLIP embedding must be non-empty.")

        self.load()
        import torch

        with self._lock:
            inputs = self._processor(
                text=cleaned,
                return_tensors="pt",
                padding=True,
                truncation=True,
            )
            input_ids = inputs["input_ids"].to(self.device)
            attention_mask = inputs["attention_mask"].to(self.device)
            with torch.no_grad():
                features = _extract_feature_tensor(
                    self._model.get_text_features(
                        input_ids=input_ids,
                        attention_mask=attention_mask,
                    )
                )
            arr = features.detach().cpu().numpy().astype(np.float32)

        normalized = _l2_normalize(arr)
        self._dimension = int(normalized.shape[1])
        return normalized.tolist()

    @staticmethod
    def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
        """Compute cosine similarity in [-1.0, 1.0] between two embeddings."""
        a = np.asarray(vec_a, dtype=np.float32)
        b = np.asarray(vec_b, dtype=np.float32)
        denom = float(np.linalg.norm(a) * np.linalg.norm(b))
        if denom == 0.0:
            return 0.0
        return float(np.dot(a, b) / denom)


def generate_clip_image_embedding(
    image_input: bytes | Image.Image | str | Path,
    *,
    embedder: CLIPEmbedder | None = None,
) -> dict[str, Any]:
    """Standalone inference function returning JSON-compatible CLIP embedding metadata."""
    active = embedder or CLIPEmbedder()
    vector = active.embed_image(image_input)
    return {
        "model_name": active.model_name,
        "dimensions": len(vector),
        "embedding": vector,
    }
