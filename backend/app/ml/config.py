"""Configuration for FindMyThings AI Member 3 ML & Computer Vision modules."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class MLSettings(BaseSettings):
    """Runtime settings for YOLO, CLIP, Sentence Transformers, FAISS, and EasyOCR."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # Global ML lifecycle controls
    ML_AUTO_LOAD: bool = False
    ML_DEVICE: str = "auto"  # "auto" | "cpu" | "cuda" | "mps"
    ML_MODELS_CACHE_DIR: str = "./ml_cache"

    # YOLO object detection
    ML_YOLO_MODEL: str = "yolov8n.pt"
    ML_YOLO_CONF_THRESHOLD: float = 0.25
    ML_YOLO_IOU_THRESHOLD: float = 0.45
    ML_YOLO_MAX_DETECTIONS: int = 50
    ML_YOLO_CROP_PADDING: float = 0.04  # 4% bbox padding around object crops

    # CLIP image & text-to-image embeddings
    ML_CLIP_MODEL: str = "openai/clip-vit-base-patch32"

    # Sentence Transformers semantic text embeddings
    ML_TEXT_EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"

    # Persistent FAISS vector store
    ML_FAISS_INDEX_DIR: str = "./data/faiss_index"
    ML_FAISS_DEFAULT_TOP_K: int = 10
    ML_FAISS_MIN_SIMILARITY: float = 0.15

    # EasyOCR document text extraction
    ML_OCR_LANGUAGES: str = "en"
    ML_OCR_MIN_CONFIDENCE: float = 0.20

    # Visual inventory change detection matching thresholds
    ML_COMPARE_MATCH_THRESHOLD: float = 0.50
    ML_COMPARE_CROSS_LOCATION_THRESHOLD: float = 0.72

    @property
    def ocr_language_list(self) -> list[str]:
        langs = [lang.strip() for lang in self.ML_OCR_LANGUAGES.split(",") if lang.strip()]
        return langs or ["en"]

    @property
    def faiss_dir_path(self) -> Path:
        return Path(self.ML_FAISS_INDEX_DIR)


def resolve_device(preferred: str = "auto") -> str:
    """Resolve PyTorch execution device safely without crashing if torch is absent."""
    pref = (preferred or "auto").strip().lower()
    if pref in {"cpu", "cuda", "mps"}:
        return pref
    try:
        import torch

        if torch.cuda.is_available():
            return "cuda"
        if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
            return "mps"
    except Exception:
        pass
    return "cpu"


@lru_cache(maxsize=1)
def get_ml_settings() -> MLSettings:
    return MLSettings()
