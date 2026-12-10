"""Safe runtime bootstrapper for Member 3 ML modules (YOLO, CLIP, ST, FAISS, EasyOCR)."""
from __future__ import annotations

import logging
from typing import Iterable

from app.ml.config import get_ml_settings
from app.ml.registry import ml_registry

logger = logging.getLogger(__name__)

ALL_COMPONENTS = ("yolo", "clip", "sentence_transformers", "faiss", "easyocr", "stt")


def load_ml_models(
    *,
    components: Iterable[str] | None = None,
    eager_load: bool = False,
    faiss_index_dir: str | None = None,
) -> dict[str, bool | str]:
    """Attach Member 3 ML providers onto `ml_registry` gracefully.

    Follows Development Rules #5, #7, and #17:
    - Uses pretrained models only.
    - If a library or model fails to initialize, leaves that registry slot as `None`
      rather than substituting fabricated outputs.
    """
    settings = get_ml_settings()
    selected = set(components) if components is not None else set(ALL_COMPONENTS)
    results: dict[str, bool | str] = {}

    if "yolo" in selected:
        try:
            from app.ml.detection.yolo_detector import YOLOObjectDetector

            detector = YOLOObjectDetector(eager_load=eager_load)
            ml_registry.detector = detector
            results["yolo"] = True
        except Exception as exc:
            logger.warning("Failed to initialize YOLO detector: %s", exc)
            ml_registry.detector = None
            results["yolo"] = f"error: {exc}"

    if "clip" in selected:
        try:
            from app.ml.embeddings.clip_embedder import CLIPEmbedder

            clip_emb = CLIPEmbedder(eager_load=eager_load)
            ml_registry.image_embedder = clip_emb
            results["clip"] = True
        except Exception as exc:
            logger.warning("Failed to initialize CLIP embedder: %s", exc)
            ml_registry.image_embedder = None
            results["clip"] = f"error: {exc}"

    if "sentence_transformers" in selected:
        try:
            from app.ml.embeddings.text_embedder import SentenceTransformerEmbedder

            text_emb = SentenceTransformerEmbedder(eager_load=eager_load)
            ml_registry.text_embedder = text_emb
            results["sentence_transformers"] = True
        except Exception as exc:
            logger.warning("Failed to initialize Sentence Transformers embedder: %s", exc)
            ml_registry.text_embedder = None
            results["sentence_transformers"] = f"error: {exc}"

    if "faiss" in selected:
        try:
            import faiss  # noqa: F401
            from app.ml.search.faiss_store import FAISSVectorStore

            store = FAISSVectorStore(index_dir=faiss_index_dir or settings.ML_FAISS_INDEX_DIR)
            ml_registry.vector_search = store
            results["faiss"] = True
        except Exception as exc:
            logger.warning("Failed to initialize FAISS vector store: %s", exc)
            ml_registry.vector_search = None
            results["faiss"] = f"error: {exc}"

    if "easyocr" in selected:
        try:
            from app.ml.ocr.easyocr_extractor import EasyOCRExtractor

            ocr = EasyOCRExtractor(eager_load=eager_load)
            ml_registry.ocr = ocr
            results["easyocr"] = True
        except Exception as exc:
            logger.warning("Failed to initialize EasyOCR extractor: %s", exc)
            ml_registry.ocr = None
            results["easyocr"] = f"error: {exc}"

    if "stt" in selected:
        try:
            from app.ml.intelligence_bridge import load_member4_stt_provider

            stt_provider = load_member4_stt_provider()
            if stt_provider is not None:
                ml_registry.stt = stt_provider
                results["stt"] = True
            else:
                ml_registry.stt = None
                results["stt"] = "unavailable: no local STT wheel installed"
        except Exception as exc:
            logger.warning("Failed to initialize Member 4 STT provider: %s", exc)
            ml_registry.stt = None
            results["stt"] = f"error: {exc}"

    return results


def unload_ml_models() -> None:
    """Clear all loaded ML providers from `ml_registry`."""
    ml_registry.detector = None
    ml_registry.image_embedder = None
    ml_registry.text_embedder = None
    ml_registry.vector_search = None
    ml_registry.ocr = None
    ml_registry.stt = None
