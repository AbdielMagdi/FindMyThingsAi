"""Pretrained EasyOCR document & label text extraction module (Member 3)."""
from __future__ import annotations

from pathlib import Path
import threading
import time
from typing import Any

import numpy as np
from PIL import Image

from app.ml.config import get_ml_settings, resolve_device
from app.ml.detection.crop_utils import load_pil_image, xyxy_to_normalized_bbox
from app.ml.ocr.redaction import classify_document_type, redact_sensitive_text


class EasyOCRExtractor:
    """EasyOCR wrapper returning structured, privacy-redacted JSON-compatible OCR results.

    Implements `app.ml.interfaces.OCRProcessorProtocol`.
    """

    def __init__(
        self,
        languages: list[str] | None = None,
        *,
        device: str | None = None,
        min_confidence: float | None = None,
        eager_load: bool = False,
    ) -> None:
        settings = get_ml_settings()
        self.languages = languages or settings.ocr_language_list
        self.device = resolve_device(device or settings.ML_DEVICE)
        self.min_confidence = (
            min_confidence if min_confidence is not None else settings.ML_OCR_MIN_CONFIDENCE
        )
        self._reader: Any = None
        self._lock = threading.RLock()
        if eager_load:
            self.load()

    @property
    def is_loaded(self) -> bool:
        return self._reader is not None

    def load(self) -> None:
        """Load pretrained EasyOCR reader once (thread-safe)."""
        with self._lock:
            if self._reader is not None:
                return
            try:
                import easyocr
            except ImportError as exc:
                raise RuntimeError(
                    "easyocr is not installed. Run: pip install -r requirements-ml.txt"
                ) from exc

            model_dir = Path(get_ml_settings().ML_MODELS_CACHE_DIR) / "easyocr"
            model_dir.mkdir(parents=True, exist_ok=True)
            use_gpu = self.device == "cuda"
            self._reader = easyocr.Reader(
                self.languages,
                gpu=use_gpu,
                model_storage_directory=str(model_dir),
                verbose=False,
            )

    def extract_text(
        self,
        image_bytes: bytes | Image.Image | str | Path,
        redact_sensitive: bool = True,
        *,
        min_confidence: float | None = None,
    ) -> dict[str, Any]:
        """Extract text from a document, warranty card, receipt, or label image."""
        if isinstance(image_bytes, (str, Path)):
            pil_image = load_pil_image(Path(image_bytes).read_bytes())
        else:
            pil_image = load_pil_image(image_bytes)

        width, height = pil_image.size
        np_image = np.array(pil_image)
        conf_floor = min_confidence if min_confidence is not None else self.min_confidence

        self.load()
        start = time.perf_counter()
        with self._lock:
            raw_results = self._reader.readtext(np_image, detail=1, paragraph=False)
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)

        lines: list[dict[str, Any]] = []
        raw_texts: list[str] = []
        confidences: list[float] = []

        for quad, text, score in raw_results:
            cleaned = str(text or "").strip()
            conf = max(0.0, min(1.0, float(score)))
            if not cleaned or conf < conf_floor:
                continue

            xs = [float(pt[0]) for pt in quad]
            ys = [float(pt[1]) for pt in quad]
            bbox = xyxy_to_normalized_bbox(min(xs), min(ys), max(xs), max(ys), width, height)

            raw_texts.append(cleaned)
            confidences.append(conf)
            lines.append(
                {
                    "text": cleaned,
                    "confidence": round(conf, 4),
                    "bbox": bbox,
                }
            )

        full_text = "\n".join(raw_texts).strip()
        avg_confidence = round(sum(confidences) / len(confidences), 4) if confidences else 0.0
        doc_type = classify_document_type(full_text)

        redacted_fields: list[str] = []
        output_text = full_text
        if redact_sensitive and full_text:
            output_text, redacted_fields = redact_sensitive_text(full_text)
            for line in lines:
                line_redacted, _ = redact_sensitive_text(line["text"])
                line["text"] = line_redacted

        return {
            "extracted_text": output_text,
            "redacted_sensitive_fields": redacted_fields,
            "confidence": avg_confidence,
            "document_type": doc_type,
            "line_count": len(lines),
            "lines": lines,
            "inference_time_ms": elapsed_ms,
        }


def extract_document_text(
    image_input: bytes | Image.Image | str | Path,
    *,
    extractor: EasyOCRExtractor | None = None,
    redact_sensitive: bool = True,
) -> dict[str, Any]:
    """Standalone inference function returning JSON-compatible OCR results."""
    active = extractor or EasyOCRExtractor()
    return active.extract_text(image_input, redact_sensitive=redact_sensitive)
