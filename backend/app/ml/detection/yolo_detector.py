"""Pretrained YOLO multiple object detection module (Member 3)."""
from __future__ import annotations

from pathlib import Path
import threading
import time
from typing import Any
import uuid

from PIL import Image

from app.ml.config import get_ml_settings, resolve_device
from app.ml.detection.categories import format_display_label, map_label_to_category
from app.ml.detection.crop_utils import (
    bytes_to_data_uri,
    extract_crop_bytes,
    load_pil_image,
    normalized_bbox_to_pixel_box,
    xyxy_to_normalized_bbox,
)


class YOLOObjectDetector:
    """Ultralytics YOLO detector returning JSON-compatible detections, boxes, and crops."""

    def __init__(
        self,
        model_name: str | None = None,
        *,
        device: str | None = None,
        conf_threshold: float | None = None,
        iou_threshold: float | None = None,
        max_detections: int | None = None,
        crop_padding: float | None = None,
        eager_load: bool = False,
    ) -> None:
        settings = get_ml_settings()
        self.model_name = model_name or settings.ML_YOLO_MODEL
        self.device = resolve_device(device or settings.ML_DEVICE)
        self.conf_threshold = (
            conf_threshold if conf_threshold is not None else settings.ML_YOLO_CONF_THRESHOLD
        )
        self.iou_threshold = (
            iou_threshold if iou_threshold is not None else settings.ML_YOLO_IOU_THRESHOLD
        )
        self.max_detections = (
            max_detections if max_detections is not None else settings.ML_YOLO_MAX_DETECTIONS
        )
        self.crop_padding = (
            crop_padding if crop_padding is not None else settings.ML_YOLO_CROP_PADDING
        )
        self._model: Any = None
        self._lock = threading.RLock()
        if eager_load:
            self.load()

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    def load(self) -> None:
        """Load pretrained Ultralytics YOLO weights once (thread-safe)."""
        with self._lock:
            if self._model is not None:
                return
            try:
                from ultralytics import YOLO
            except ImportError as exc:
                raise RuntimeError(
                    "ultralytics is not installed. Run: pip install -r requirements-ml.txt"
                ) from exc

            model_path = self._resolve_model_path()
            self._model = YOLO(model_path)

    def _resolve_model_path(self) -> str:
        candidate = Path(self.model_name)
        if candidate.is_file():
            return str(candidate)
        cache_dir = Path(get_ml_settings().ML_MODELS_CACHE_DIR) / "yolo"
        cache_dir.mkdir(parents=True, exist_ok=True)
        cached = cache_dir / candidate.name
        if cached.is_file():
            return str(cached)
        # Ultralytics automatically downloads pretrained weights when given the standard name
        return str(cached) if candidate.suffix == ".pt" and candidate.parent == Path(".") else self.model_name

    def detect(
        self,
        image_bytes: bytes | Image.Image | str | Path,
        *,
        conf_threshold: float | None = None,
        iou_threshold: float | None = None,
        max_detections: int | None = None,
        include_crop_base64: bool = False,
        crop_padding: float | None = None,
    ) -> dict[str, Any]:
        """Run multi-object YOLO inference and return a structured JSON-compatible dict."""
        if isinstance(image_bytes, (str, Path)):
            raw_bytes = Path(image_bytes).read_bytes()
            pil_image = load_pil_image(raw_bytes)
        else:
            pil_image = load_pil_image(image_bytes)

        width, height = pil_image.size
        conf = conf_threshold if conf_threshold is not None else self.conf_threshold
        iou = iou_threshold if iou_threshold is not None else self.iou_threshold
        max_det = max_detections if max_detections is not None else self.max_detections
        pad = crop_padding if crop_padding is not None else self.crop_padding

        self.load()

        start = time.perf_counter()
        with self._lock:
            results = self._model.predict(
                source=pil_image,
                conf=conf,
                iou=iou,
                max_det=max_det,
                device=self.device,
                verbose=False,
            )
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)

        detections: list[dict[str, Any]] = []
        if results:
            res = results[0]
            names_map: dict[int, str] = getattr(res, "names", None) or getattr(self._model, "names", {})
            boxes = getattr(res, "boxes", None)
            if boxes is not None and len(boxes) > 0:
                xyxy_list = boxes.xyxy.cpu().tolist()
                conf_list = boxes.conf.cpu().tolist()
                cls_list = boxes.cls.cpu().tolist()

                for xyxy, score, cls_idx in zip(xyxy_list, conf_list, cls_list):
                    class_id = int(cls_idx)
                    raw_label = str(names_map.get(class_id, f"class_{class_id}"))
                    bbox = xyxy_to_normalized_bbox(
                        xyxy[0], xyxy[1], xyxy[2], xyxy[3], width, height
                    )
                    px_box = normalized_bbox_to_pixel_box(bbox, width, height, padding_ratio=0.0)
                    det_item: dict[str, Any] = {
                        "detection_id": f"det-{uuid.uuid4().hex[:12]}",
                        "label": format_display_label(raw_label),
                        "raw_label": raw_label.lower(),
                        "class_id": class_id,
                        "category": map_label_to_category(raw_label),
                        "confidence": round(max(0.0, min(1.0, float(score))), 4),
                        "bbox": bbox,
                        "bbox_px": px_box.to_dict(),
                    }
                    if include_crop_base64:
                        crop_jpg = extract_crop_bytes(pil_image, bbox, padding_ratio=pad)
                        det_item["crop_base64"] = bytes_to_data_uri(crop_jpg, "image/jpeg")
                    detections.append(det_item)

        detections.sort(key=lambda item: item["confidence"], reverse=True)

        return {
            "model_name": Path(self.model_name).name,
            "image_width": width,
            "image_height": height,
            "inference_time_ms": elapsed_ms,
            "detection_count": len(detections),
            "detections": detections,
        }

    def extract_crops(
        self,
        image_input: bytes | Image.Image | str | Path,
        detections: list[dict[str, Any]],
        *,
        padding_ratio: float | None = None,
        image_format: str = "JPEG",
    ) -> dict[str, bytes]:
        """Extract encoded crop bytes keyed by `detection_id`."""
        if isinstance(image_input, (str, Path)):
            pil_image = load_pil_image(Path(image_input).read_bytes())
        else:
            pil_image = load_pil_image(image_input)

        pad = padding_ratio if padding_ratio is not None else self.crop_padding
        crops: dict[str, bytes] = {}
        for det in detections:
            det_id = str(det["detection_id"])
            bbox = det["bbox"]
            crops[det_id] = extract_crop_bytes(
                pil_image, bbox, padding_ratio=pad, image_format=image_format
            )
        return crops


def detect_objects_in_image(
    image_input: bytes | Image.Image | str | Path,
    *,
    detector: YOLOObjectDetector | None = None,
    conf_threshold: float | None = None,
    include_crop_base64: bool = False,
) -> dict[str, Any]:
    """Standalone convenience inference function returning JSON-compatible detections."""
    active = detector or YOLOObjectDetector()
    return active.detect(
        image_input,
        conf_threshold=conf_threshold,
        include_crop_base64=include_crop_base64,
    )
