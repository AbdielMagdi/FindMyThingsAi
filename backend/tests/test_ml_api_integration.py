"""FastAPI integration tests for Member 3 ML endpoints (detect, OCR, embeddings, search, compare, FAISS)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from PIL import Image
import pytest

from app.ml.detection.crop_utils import encode_pil_image, load_pil_image
from app.ml.loader import unload_ml_models
from app.ml.ocr.redaction import classify_document_type, redact_sensitive_text
from app.ml.registry import ml_registry
from app.ml.search.faiss_store import FAISSVectorStore
from tests.conftest import register_and_get_headers


def _make_jpeg(color: tuple[int, int, int]) -> bytes:
    return encode_pil_image(Image.new("RGB", (240, 180), color=color), image_format="JPEG")


class _ColorAwareTestImageEmbedder:
    """Deterministic RGB-histogram embedder for fast offline FastAPI endpoint integration tests."""

    model_name = "test-clip-rgb"

    def embed_image(self, image_bytes: bytes) -> list[float]:
        img = load_pil_image(image_bytes)
        r, g, b = img.resize((1, 1)).getpixel((0, 0))
        vec = [float(r) + 1.0, float(g) + 1.0, float(b) + 1.0, 10.0]
        norm = sum(v * v for v in vec) ** 0.5
        return [v / norm for v in vec]

    def embed_images_batch(self, images: list[bytes]) -> list[list[float]]:
        return [self.embed_image(img) for img in images]

    def embed_text_for_image(self, text: str) -> list[float]:
        low = text.lower()
        if "red" in low or "mug" in low:
            vec = [250.0, 20.0, 20.0, 10.0]
        elif "blue" in low or "laptop" in low:
            vec = [20.0, 30.0, 250.0, 10.0]
        else:
            vec = [20.0, 220.0, 40.0, 10.0]
        norm = sum(v * v for v in vec) ** 0.5
        return [v / norm for v in vec]


class _KeywordVectorTextEmbedder:
    model_name = "test-st-mini"

    def embed_text(self, text: str) -> list[float]:
        low = text.lower()
        vec = [
            1.0 if any(k in low for k in ("laptop", "computer", "macbook", "notebook")) else 0.05,
            1.0 if any(k in low for k in ("charger", "cable", "adapter", "power")) else 0.05,
            1.0 if any(k in low for k in ("mug", "cup", "coffee", "kitchen")) else 0.05,
            1.0 if any(k in low for k in ("warranty", "receipt", "bill", "document")) else 0.05,
        ]
        norm = sum(v * v for v in vec) ** 0.5
        return [v / norm for v in vec]

    def embed_texts_batch(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_text(t) for t in texts]


class _StubDetector:
    model_name = "test-yolov8n.pt"

    def detect(self, image_bytes: bytes, **_kwargs: Any) -> dict[str, Any]:
        img = load_pil_image(image_bytes)
        w, h = img.size
        return {
            "model_name": self.model_name,
            "image_width": w,
            "image_height": h,
            "inference_time_ms": 12.5,
            "detection_count": 2,
            "detections": [
                {
                    "detection_id": "det-001",
                    "label": "Laptop",
                    "raw_label": "laptop",
                    "class_id": 63,
                    "category": "Electronics",
                    "confidence": 0.93,
                    "bbox": {"x": 0.1, "y": 0.15, "width": 0.4, "height": 0.45},
                    "bbox_px": {"x1": 24, "y1": 27, "x2": 120, "y2": 108},
                },
                {
                    "detection_id": "det-002",
                    "label": "Cup",
                    "raw_label": "cup",
                    "class_id": 41,
                    "category": "Kitchen & Dining",
                    "confidence": 0.86,
                    "bbox": {"x": 0.6, "y": 0.3, "width": 0.25, "height": 0.35},
                    "bbox_px": {"x1": 144, "y1": 54, "x2": 204, "y2": 117},
                },
            ],
        }


class _StubOCR:
    def extract_text(self, image_bytes: bytes, redact_sensitive: bool = True) -> dict[str, Any]:
        _ = load_pil_image(image_bytes)
        raw = "WARRANTY CERTIFICATE\nSerial: SN-778899\nSupport: help@brand.com\nPhone: 415-555-0199"
        if redact_sensitive:
            text, fields = redact_sensitive_text(raw)
        else:
            text, fields = raw, []
        return {
            "extracted_text": text,
            "redacted_sensitive_fields": fields,
            "confidence": 0.91,
            "document_type": classify_document_type(raw),
            "line_count": 4,
            "lines": [],
            "inference_time_ms": 18.2,
        }


@pytest.fixture()
def loaded_test_ml(tmp_path: Path):
    """Attach deterministic ML providers + real persistent FAISSVectorStore for API tests."""
    store = FAISSVectorStore(index_dir=tmp_path / "api_faiss", image_dim=4, text_dim=4)
    ml_registry.detector = _StubDetector()
    ml_registry.image_embedder = _ColorAwareTestImageEmbedder()
    ml_registry.text_embedder = _KeywordVectorTextEmbedder()
    ml_registry.vector_search = store
    ml_registry.ocr = _StubOCR()
    try:
        yield store
    finally:
        unload_ml_models()


def test_full_ml_endpoints_and_auto_indexing_flow(client: TestClient, loaded_test_ml: FAISSVectorStore) -> None:
    headers, _ = register_and_get_headers(client, "mluser@example.com", "ML User")
    hh_id = client.post("/api/v1/households", headers=headers, json={"name": "AI Apartment"}).json()["id"]
    desk_id = client.post(
        "/api/v1/locations",
        headers=headers,
        json={"household_id": hh_id, "name": "Study Desk", "location_type": "furniture"},
    ).json()["id"]

    # 1. /health reports loaded Member 3 ML modules
    health = client.get("/api/v1/health").json()
    assert health["models_loaded"]["yolo"] is True
    assert health["models_loaded"]["clip"] is True
    assert health["models_loaded"]["sentence_transformers"] is True
    assert health["models_loaded"]["faiss"] is True
    assert health["models_loaded"]["easyocr"] is True

    blue_img = _make_jpeg((20, 30, 240))
    red_img = _make_jpeg((240, 20, 20))

    # 2. POST /ai/detect returns bboxes, labels, confidence, and uploaded crop URLs + optional OCR
    det_resp = client.post(
        "/api/v1/ai/detect",
        headers=headers,
        data={"household_id": hh_id, "run_ocr": "true", "redact_sensitive": "true"},
        files={"file": ("desk.jpg", blue_img, "image/jpeg")},
    )
    assert det_resp.status_code == 200, det_resp.text
    det_data = det_resp.json()
    assert len(det_data["detections"]) == 2
    assert det_data["detections"][0]["cropped_image_url"] is not None
    assert det_data["ocr_preview"]["document_type"] == "warranty"
    assert "email" in det_data["ocr_preview"]["redacted_sensitive_fields"]

    # 3. POST /ai/ocr extracts & redacts PII
    ocr_resp = client.post(
        "/api/v1/ai/ocr",
        headers=headers,
        data={"redact_sensitive": "true"},
        files={"file": ("warranty.jpg", blue_img, "image/jpeg")},
    )
    assert ocr_resp.status_code == 200
    assert "[REDACTED_EMAIL]" in ocr_resp.json()["extracted_text"]

    # 4. POST /ai/embeddings/image and /ai/embeddings/text
    img_emb = client.post(
        "/api/v1/ai/embeddings/image",
        headers=headers,
        files={"file": ("item.jpg", blue_img, "image/jpeg")},
    )
    assert img_emb.status_code == 200
    assert img_emb.json()["dimensions"] == 4

    txt_emb = client.post(
        "/api/v1/ai/embeddings/text",
        headers=headers,
        json={"text": "Where is my notebook computer?"},
    )
    assert txt_emb.status_code == 200
    assert txt_emb.json()["dimensions"] == 4

    # 5. Register two objects with images -> automatically indexed into persistent FAISS!
    laptop_meta = {
        "household_id": hh_id,
        "location_id": desk_id,
        "name": "MacBook Pro Laptop",
        "category": "Electronics",
        "tags": ["laptop"],
        "bbox": {"x": 0.1, "y": 0.15, "width": 0.4, "height": 0.45},
    }
    laptop_resp = client.post(
        "/api/v1/objects",
        headers=headers,
        data={"metadata": json.dumps(laptop_meta)},
        files={"image": ("laptop.jpg", blue_img, "image/jpeg")},
    )
    assert laptop_resp.status_code == 201, laptop_resp.text
    laptop_id = laptop_resp.json()["id"]

    mug_meta = {
        "household_id": hh_id,
        "location_id": desk_id,
        "name": "Ceramic Coffee Mug",
        "category": "Kitchen & Dining",
        "tags": ["mug"],
    }
    mug_resp = client.post(
        "/api/v1/objects",
        headers=headers,
        data={"metadata": json.dumps(mug_meta)},
        files={"image": ("mug.jpg", red_img, "image/jpeg")},
    )
    assert mug_resp.status_code == 201, mug_resp.text
    mug_id = mug_resp.json()["id"]

    # Check FAISS index stats endpoint
    stats = client.get("/api/v1/ai/index/stats", headers=headers)
    assert stats.status_code == 200
    assert stats.json()["image_index"]["total_objects"] == 2
    assert stats.json()["text_index"]["total_objects"] == 2

    # 6. POST /ai/search/image (Image-to-Image retrieval)
    img_search = client.post(
        "/api/v1/ai/search/image",
        headers=headers,
        data={"household_id": hh_id},
        files={"file": ("query_red.jpg", red_img, "image/jpeg")},
    )
    assert img_search.status_code == 200, img_search.text
    img_results = img_search.json()["results"]
    assert img_results[0]["object"]["id"] == mug_id
    assert img_results[0]["match_type"] == "visual"

    # 7. POST /ai/search/text-to-image (Cross-modal CLIP text-to-image retrieval)
    t2i = client.post(
        "/api/v1/ai/search/text-to-image",
        headers=headers,
        json={"household_id": hh_id, "query": "find the blue laptop"},
    )
    assert t2i.status_code == 200, t2i.text
    assert t2i.json()["results"][0]["object"]["id"] == laptop_id

    # 8. POST /ai/search/text uses semantic boost (finds "MacBook Pro Laptop" for "portable computer")
    sem_text = client.post(
        "/api/v1/ai/search/text",
        headers=headers,
        json={"household_id": hh_id, "query": "portable computer"},
    )
    assert sem_text.status_code == 200
    assert sem_text.json()["results"][0]["object"]["id"] == laptop_id

    # 9. POST /intelligence/compare matches Laptop (unchanged) + Cup vs Ceramic Coffee Mug (unchanged)
    cmp_resp = client.post(
        "/api/v1/intelligence/compare",
        headers=headers,
        data={"household_id": hh_id, "location_id": desk_id},
        files={"file": ("desk_after.jpg", blue_img, "image/jpeg")},
    )
    assert cmp_resp.status_code == 200, cmp_resp.text
    cmp_data = cmp_resp.json()
    assert cmp_data["location_id"] == desk_id
    assert cmp_data["summary"]["unchanged_count"] >= 1

    # 10. POST /ai/index/sync rebuilds index cleanly
    sync_resp = client.post(
        "/api/v1/ai/index/sync",
        headers=headers,
        data={"household_id": hh_id},
    )
    assert sync_resp.status_code == 200
    assert sync_resp.json()["objects_scanned"] == 2
