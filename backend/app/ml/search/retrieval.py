"""Multimodal retrieval engine: Image-to-Image, Text-to-Image (CLIP), and Semantic Text search (Member 3)."""
from __future__ import annotations

from pathlib import Path
import time
from typing import Any

from PIL import Image

from app.ml.embeddings.clip_embedder import CLIPEmbedder
from app.ml.embeddings.text_embedder import SentenceTransformerEmbedder
from app.ml.search.faiss_store import FAISSVectorStore


class MultimodalRetriever:
    """High-level retrieval engine combining CLIP, Sentence Transformers, and FAISS."""

    def __init__(
        self,
        *,
        vector_store: FAISSVectorStore,
        clip_embedder: CLIPEmbedder | None = None,
        text_embedder: SentenceTransformerEmbedder | None = None,
    ) -> None:
        self.vector_store = vector_store
        self.clip_embedder = clip_embedder
        self.text_embedder = text_embedder

    def index_object_image(
        self,
        *,
        object_id: str,
        household_id: str,
        image_input: bytes | Image.Image | str | Path,
        image_id: str | None = None,
        extra: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Embed an object image with CLIP and persist it in the FAISS image index."""
        if self.clip_embedder is None:
            raise RuntimeError("CLIPEmbedder is required to index object images.")
        vector = self.clip_embedder.embed_image(image_input)
        vid = self.vector_store.upsert_image_vector(
            object_id=object_id,
            household_id=household_id,
            vector=vector,
            image_id=image_id,
            extra=extra,
        )
        return {
            "object_id": object_id,
            "household_id": household_id,
            "vector_id": vid,
            "dimensions": len(vector),
            "model_name": self.clip_embedder.model_name,
        }

    def index_object_text(
        self,
        *,
        object_id: str,
        household_id: str,
        text: str,
        extra: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Embed an object's metadata/OCR text with Sentence Transformers and persist in FAISS."""
        if self.text_embedder is None:
            raise RuntimeError("SentenceTransformerEmbedder is required to index object text.")
        vector = self.text_embedder.embed_text(text)
        vid = self.vector_store.upsert_text_vector(
            object_id=object_id,
            household_id=household_id,
            vector=vector,
            extra=extra,
        )
        return {
            "object_id": object_id,
            "household_id": household_id,
            "vector_id": vid,
            "dimensions": len(vector),
            "model_name": self.text_embedder.model_name,
        }

    def search_image_to_image(
        self,
        *,
        household_id: str,
        image_input: bytes | Image.Image | str | Path,
        top_k: int = 10,
        min_score: float | None = None,
    ) -> dict[str, Any]:
        """Retrieve visually similar household objects from a reference photograph (CLIP + FAISS)."""
        if self.clip_embedder is None:
            raise RuntimeError("CLIPEmbedder is required for image-to-image retrieval.")
        start = time.perf_counter()
        query_vec = self.clip_embedder.embed_image(image_input)
        hits = self.vector_store.search_by_image_vector(
            household_id=household_id,
            vector=query_vec,
            top_k=top_k,
            min_score=min_score,
        )
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return {
            "mode": "image_to_image",
            "model_name": self.clip_embedder.model_name,
            "household_id": household_id,
            "latency_ms": elapsed_ms,
            "results": [
                {"object_id": obj_id, "score": score, "match_type": "visual"}
                for obj_id, score in hits
            ],
        }

    def search_text_to_image(
        self,
        *,
        household_id: str,
        query: str,
        top_k: int = 10,
        min_score: float = 0.16,
    ) -> dict[str, Any]:
        """Cross-modal text-to-image retrieval using CLIP's shared text-image embedding space."""
        if self.clip_embedder is None:
            raise RuntimeError("CLIPEmbedder is required for text-to-image semantic retrieval.")
        start = time.perf_counter()
        text_vec = self.clip_embedder.embed_text_for_image(query)
        hits = self.vector_store.search_by_image_vector(
            household_id=household_id,
            vector=text_vec,
            top_k=top_k,
            min_score=min_score,
        )
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return {
            "mode": "text_to_image",
            "model_name": self.clip_embedder.model_name,
            "household_id": household_id,
            "query": query,
            "latency_ms": elapsed_ms,
            "results": [
                {"object_id": obj_id, "score": score, "match_type": "semantic"}
                for obj_id, score in hits
            ],
        }

    def search_text_semantic(
        self,
        *,
        household_id: str,
        query: str,
        top_k: int = 10,
        min_score: float | None = None,
        include_clip_text_to_image: bool = True,
        text_weight: float = 0.65,
        clip_weight: float = 0.35,
    ) -> dict[str, Any]:
        """Hybrid semantic search combining Sentence Transformers text index & CLIP text-to-image."""
        start = time.perf_counter()
        merged: dict[str, float] = {}
        sources: dict[str, set[str]] = {}

        if self.text_embedder is not None and self.vector_store.text_index.total_vectors > 0:
            t_vec = self.text_embedder.embed_text(query)
            for obj_id, score in self.vector_store.search_by_text_vector(
                household_id=household_id,
                vector=t_vec,
                top_k=top_k * 2,
                min_score=min_score,
            ):
                merged[obj_id] = score * text_weight if include_clip_text_to_image else score
                sources.setdefault(obj_id, set()).add("text_semantic")

        if (
            include_clip_text_to_image
            and self.clip_embedder is not None
            and self.vector_store.image_index.total_vectors > 0
        ):
            # CLIP text-image cosine scores typically peak in ~0.20-0.36; gently rescale for fusion
            c_vec = self.clip_embedder.embed_text_for_image(query)
            for obj_id, raw_score in self.vector_store.search_by_image_vector(
                household_id=household_id,
                vector=c_vec,
                top_k=top_k * 2,
                min_score=0.18,
            ):
                calibrated = min(1.0, max(0.0, (raw_score - 0.15) / 0.25))
                if obj_id in merged:
                    merged[obj_id] = min(1.0, merged[obj_id] + calibrated * clip_weight)
                else:
                    merged[obj_id] = calibrated * (clip_weight + 0.35)
                sources.setdefault(obj_id, set()).add("text_to_image")

        ranked = sorted(merged.items(), key=lambda pair: pair[1], reverse=True)[:top_k]
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return {
            "mode": "hybrid_semantic",
            "household_id": household_id,
            "query": query,
            "latency_ms": elapsed_ms,
            "results": [
                {
                    "object_id": obj_id,
                    "score": round(score, 4),
                    "match_type": "hybrid" if len(sources.get(obj_id, set())) > 1 else "semantic",
                    "signals": sorted(sources.get(obj_id, set())),
                }
                for obj_id, score in ranked
            ],
        }
