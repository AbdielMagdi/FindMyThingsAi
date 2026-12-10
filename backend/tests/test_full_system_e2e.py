"""Full-Stack Cross-Member End-to-End Integration Tests (Members 1 + 2 + 3 + 4).

Exercises the complete FindMyThings AI pipeline through the real FastAPI app
and SQLAlchemy database:
- Member 1 contract parity (multipart metadata format & JSON response shapes)
- Member 2 auth, household RBAC, hierarchical locations, inventory CRUD, dashboard
- Member 3 YOLO detection, CLIP image retrieval, Sentence Transformer search, EasyOCR, visual compare
- Member 4 LocationFreshnessEngine delegation, VoiceSearchService query normalization,
  and BackendSpeechToTextAdapter attached directly to `ml_registry.stt`
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from PIL import Image

from app.ml.detection.crop_utils import encode_pil_image, load_pil_image
from app.ml.intelligence_bridge import is_member4_available
from app.ml.loader import unload_ml_models
from app.ml.ocr.redaction import classify_document_type, redact_sensitive_text
from app.ml.registry import ml_registry
from app.ml.search.faiss_store import FAISSVectorStore
from tests.conftest import register_and_get_headers

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.append(str(REPO_ROOT))


def _make_jpeg(color: tuple[int, int, int]) -> bytes:
    return encode_pil_image(Image.new("RGB", (240, 180), color=color), image_format="JPEG")


def _make_split_jpeg(
    left_color: tuple[int, int, int],
    right_color: tuple[int, int, int],
) -> bytes:
    img = Image.new("RGB", (240, 180), color=left_color)
    img.paste(Image.new("RGB", (120, 180), color=right_color), (120, 0))
    return encode_pil_image(img, image_format="JPEG")


class _DeterministicImageEmbedder:
    model_name = "e2e-clip-vit"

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
        if "laptop" in low:
            vec = [20.0, 40.0, 240.0, 10.0]
        elif "charger" in low:
            vec = [230.0, 30.0, 30.0, 10.0]
        else:
            vec = [30.0, 220.0, 50.0, 10.0]
        norm = sum(v * v for v in vec) ** 0.5
        return [v / norm for v in vec]


class _DeterministicTextEmbedder:
    model_name = "e2e-minilm"

    def embed_text(self, text: str) -> list[float]:
        low = text.lower()
        vec = [
            1.0 if any(k in low for k in ("laptop", "macbook", "computer")) else 0.01,
            1.0 if any(k in low for k in ("charger", "usb", "adapter", "cable")) else 0.01,
            1.0 if any(k in low for k in ("calculator", "scientific", "casio")) else 0.01,
            1.0 if any(k in low for k in ("cup", "mug", "coffee", "kitchen")) else 0.01,
            1.0 if any(k in low for k in ("warranty", "receipt", "bill", "document")) else 0.01,
        ]
        norm = sum(v * v for v in vec) ** 0.5
        return [v / norm for v in vec]

    def embed_texts_batch(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_text(t) for t in texts]


class _DeterministicYOLO:
    model_name = "e2e-yolov8n.pt"

    def detect(self, image_bytes: bytes, **_kwargs: Any) -> dict[str, Any]:
        img = load_pil_image(image_bytes)
        w, h = img.size
        return {
            "model_name": self.model_name,
            "image_width": w,
            "image_height": h,
            "inference_time_ms": 11.2,
            "detection_count": 2,
            "detections": [
                {
                    "detection_id": "det-laptop",
                    "label": "Laptop",
                    "raw_label": "laptop",
                    "class_id": 63,
                    "category": "Electronics",
                    "confidence": 0.94,
                    "bbox": {"x": 0.1, "y": 0.15, "width": 0.4, "height": 0.45},
                },
                {
                    "detection_id": "det-cup",
                    "label": "Coffee Mug",
                    "raw_label": "cup",
                    "class_id": 41,
                    "category": "Kitchen & Dining",
                    "confidence": 0.87,
                    "bbox": {"x": 0.62, "y": 0.30, "width": 0.25, "height": 0.30},
                },
            ],
        }


class _DeterministicOCR:
    def extract_text(self, image_bytes: bytes, redact_sensitive: bool = True) -> dict[str, Any]:
        _ = load_pil_image(image_bytes)
        raw = "ANKER WARRANTY CARD\nModel: 65W GaN\nEmail: owner@example.com\nPhone: 415-555-0142"
        text, fields = redact_sensitive_text(raw) if redact_sensitive else (raw, [])
        return {
            "extracted_text": text,
            "redacted_sensitive_fields": fields,
            "confidence": 0.92,
            "document_type": classify_document_type(raw),
            "line_count": 4,
            "lines": [],
        }


def test_all_four_members_integrated_end_to_end(
    client: TestClient,
    tmp_path: Path,
) -> None:
    """Verifies Member 1 contracts + Member 2 backend + Member 3 ML + Member 4 intelligence/STT."""
    assert is_member4_available() is True

    from intelligence.app.voice.providers import (
        BackendSpeechToTextAdapter,
        MockSTTProvider,
    )

    try:
        # Wire Member 3 ML providers (including real persistent FAISSVectorStore) + Member 4 STT adapter
        ml_registry.detector = _DeterministicYOLO()
        ml_registry.image_embedder = _DeterministicImageEmbedder()
        ml_registry.text_embedder = _DeterministicTextEmbedder()
        ml_registry.vector_search = FAISSVectorStore(
            index_dir=tmp_path / "e2e_faiss",
            image_dim=4,
            text_dim=5,
        )
        ml_registry.ocr = _DeterministicOCR()
        ml_registry.stt = BackendSpeechToTextAdapter(
            MockSTTProvider(
                transcript_map={
                    "find_charger.m4a": "Um, hey, where did I keep my USB-C charger?",
                    "find_warranty.m4a": "Please locate my Anker warranty card",
                }
            )
        )

        # 1. Health check reports all 6 models loaded + Member 4 attached
        health = client.get("/api/v1/health")
        assert health.status_code == 200
        h_body = health.json()
        assert h_body["status"] == "ok"
        assert h_body["models_loaded"] == {
            "yolo": True,
            "clip": True,
            "sentence_transformers": True,
            "faiss": True,
            "easyocr": True,
            "stt": True,
        }
        assert "Member 4 Intelligence module attached" in h_body["message"]

        # 2. Auth + Household + Shared Member Join (Member 2)
        owner_h, _ = register_and_get_headers(client, "alex.e2e@example.com", "Alex Rivera")
        member_h, _ = register_and_get_headers(client, "maya.e2e@example.com", "Maya Rivera")

        hh_resp = client.post(
            "/api/v1/households",
            headers=owner_h,
            json={"name": "Rivera Integrated Home"},
        )
        assert hh_resp.status_code == 201
        hh = hh_resp.json()
        hh_id = hh["id"]

        join_resp = client.post(
            "/api/v1/households/join",
            headers=member_h,
            json={"invite_code": hh["invite_code"]},
        )
        assert join_resp.status_code == 200

        # 3. Hierarchical Locations (Member 2)
        home_loc = client.post(
            "/api/v1/locations",
            headers=owner_h,
            json={"household_id": hh_id, "name": "Home", "location_type": "home"},
        ).json()["id"]
        bedroom_loc = client.post(
            "/api/v1/locations",
            headers=owner_h,
            json={
                "household_id": hh_id,
                "parent_id": home_loc,
                "name": "Bedroom",
                "location_type": "room",
            },
        ).json()["id"]
        drawer_1 = client.post(
            "/api/v1/locations",
            headers=owner_h,
            json={
                "household_id": hh_id,
                "parent_id": bedroom_loc,
                "name": "Study Drawer 1",
                "location_type": "drawer",
            },
        ).json()["id"]
        desk_top = client.post(
            "/api/v1/locations",
            headers=owner_h,
            json={
                "household_id": hh_id,
                "parent_id": home_loc,
                "name": "Study Desk Top",
                "location_type": "furniture",
            },
        ).json()["id"]

        tree = client.get(
            "/api/v1/locations/hierarchy",
            headers=owner_h,
            params={"household_id": hh_id},
        ).json()
        assert len(tree) == 1
        assert tree[0]["children"][0]["children"][0]["full_path"] == "Home > Bedroom > Study Drawer 1"

        # 4. YOLO Detection + EasyOCR PII Redaction + Multipart Registration (Members 1 + 2 + 3)
        blue_jpeg = _make_jpeg((20, 40, 240))
        red_jpeg = _make_jpeg((230, 30, 30))
        green_jpeg = _make_jpeg((30, 220, 50))

        det_resp = client.post(
            "/api/v1/ai/detect",
            headers=owner_h,
            data={"household_id": hh_id, "run_ocr": "true", "redact_sensitive": "true"},
            files={"file": ("drawer.jpg", blue_jpeg, "image/jpeg")},
        )
        assert det_resp.status_code == 200
        det_body = det_resp.json()
        assert len(det_body["detections"]) == 2
        assert "[REDACTED_EMAIL]" in det_body["ocr_preview"]["extracted_text"]
        assert det_body["ocr_preview"]["document_type"] == "warranty"

        # Register objects using Member 1's exact multipart (image + metadata JSON) contract
        laptop = client.post(
            "/api/v1/objects",
            headers=owner_h,
            data={
                "metadata": json.dumps(
                    {
                        "household_id": hh_id,
                        "location_id": drawer_1,
                        "name": "MacBook Pro Laptop",
                        "category": "Electronics",
                        "tags": ["laptop", "macbook"],
                    }
                )
            },
            files={"image": ("laptop.jpg", blue_jpeg, "image/jpeg")},
        ).json()

        charger = client.post(
            "/api/v1/objects",
            headers=owner_h,
            data={
                "metadata": json.dumps(
                    {
                        "household_id": hh_id,
                        "location_id": drawer_1,
                        "name": "USB-C Laptop Charger",
                        "category": "Chargers & Cables",
                        "tags": ["charger", "usb-c", "adapter"],
                    }
                )
            },
            files={"image": ("charger.jpg", red_jpeg, "image/jpeg")},
        ).json()

        calc = client.post(
            "/api/v1/objects",
            headers=owner_h,
            data={
                "metadata": json.dumps(
                    {
                        "household_id": hh_id,
                        "location_id": drawer_1,
                        "name": "Black Scientific Calculator",
                        "category": "Stationery",
                        "tags": ["calculator", "black"],
                    }
                )
            },
            files={"image": ("calc.jpg", green_jpeg, "image/jpeg")},
        ).json()

        warranty = client.post(
            "/api/v1/objects",
            headers=owner_h,
            json={
                "household_id": hh_id,
                "location_id": desk_top,
                "name": "Anker Charger Warranty Card",
                "category": "Documents & Bills",
                "is_document": True,
                "store_ocr_text": True,
                "ocr_extracted_text": det_body["ocr_preview"]["extracted_text"],
            },
        ).json()

        # 5. Text, Image (CLIP), and Voice (Member 4 STT + normalization) Search
        text_res = client.post(
            "/api/v1/ai/search/text",
            headers=owner_h,
            json={"household_id": hh_id, "query": "Where is my MacBook laptop?"},
        )
        assert text_res.status_code == 200
        assert text_res.json()["results"][0]["object"]["id"] == laptop["id"]

        img_res = client.post(
            "/api/v1/ai/search/image",
            headers=owner_h,
            data={"household_id": hh_id, "top_k": "5"},
            files={"file": ("ref_red.jpg", red_jpeg, "image/jpeg")},
        )
        assert img_res.status_code == 200
        assert img_res.json()["results"][0]["object"]["id"] == charger["id"]

        # Voice search with audio file -> Member 4 BackendSpeechToTextAdapter -> Member 4 normalization -> SearchService
        voice_audio_res = client.post(
            "/api/v1/ai/search/voice",
            headers=member_h,
            data={"household_id": hh_id},
            files={"audio": ("find_charger.m4a", b"audio-stream-bytes", "audio/m4a")},
        )
        assert voice_audio_res.status_code == 200
        v_body = voice_audio_res.json()
        assert v_body["query_type"] == "voice"
        assert v_body["transcribed_text"] == "Um, hey, where did I keep my USB-C charger?"
        assert v_body["query_text"] == "usb-c charger"
        assert v_body["results"][0]["object"]["id"] == charger["id"]

        # Voice document search auto-activates documents_only via Member 4 intent classifier
        voice_doc_res = client.post(
            "/api/v1/ai/search/voice",
            headers=member_h,
            data={"household_id": hh_id},
            files={"audio": ("find_warranty.m4a", b"audio-stream-bytes", "audio/m4a")},
        )
        assert voice_doc_res.status_code == 200
        assert voice_doc_res.json()["results"][0]["object"]["id"] == warranty["id"]

        # 6. Member 4 Freshness + Append-Only Location History on Move
        move_res = client.post(
            f"/api/v1/objects/{calc['id']}/report-moved",
            headers=member_h,
            json={"new_location_id": desk_top, "note": "Moved calculator to desk top"},
        )
        assert move_res.status_code == 200
        hist = client.get(f"/api/v1/intelligence/history/{calc['id']}", headers=owner_h).json()
        assert len(hist) >= 2
        paths = {entry["location_path"] for entry in hist}
        assert "Home > Bedroom > Study Drawer 1" in paths
        assert "Home > Study Desk Top" in paths

        # 7. Visual Comparison + Human-Confirmed Reconciliation (No Auto-Delete!)
        # Left half blue (Laptop present), right half green (new Coffee Mug added); red Charger missing
        after_scan_jpeg = _make_split_jpeg((20, 40, 240), (30, 220, 50))
        cmp_res = client.post(
            "/api/v1/intelligence/compare",
            headers=owner_h,
            data={"household_id": hh_id, "location_id": drawer_1},
            files={"file": ("drawer_after.jpg", after_scan_jpeg, "image/jpeg")},
        )
        assert cmp_res.status_code == 200
        cmp_body = cmp_res.json()
        assert cmp_body["summary"]["unchanged_count"] == 1
        assert cmp_body["summary"]["added_count"] == 1
        assert cmp_body["summary"]["missing_count"] == 1

        # Confirm missing charger as possibly_moved & add detected Notebook
        missing_entry = next(i for i in cmp_body["items"] if i["change_type"] == "missing")
        added_entry = next(i for i in cmp_body["items"] if i["change_type"] == "added")
        confirm_res = client.post(
            "/api/v1/intelligence/confirm-changes",
            headers=owner_h,
            json={
                "comparison_id": cmp_body["comparison_id"],
                "location_id": drawer_1,
                "actions": [
                    {
                        "temp_id": missing_entry["temp_id"],
                        "action": "mark_possibly_moved",
                        "object_id": missing_entry["existing_object"]["id"],
                    },
                    {
                        "temp_id": added_entry["temp_id"],
                        "action": "confirm_add",
                        "object_name": "Study Notebook",
                        "category": "Stationery",
                    },
                ],
            },
        )
        assert confirm_res.status_code == 200
        assert confirm_res.json()["added_count"] == 1

        # Verify Member 4 freshness engine reports possibly_moved with honest disclaimer
        charger_fresh = client.get(
            f"/api/v1/intelligence/freshness/{charger['id']}",
            headers=owner_h,
        ).json()
        assert charger_fresh["status"] == "possibly_moved"
        assert "verify" in charger_fresh["disclaimer"].lower()

        # 8. Recommendations & Dashboard Aggregation
        recs = client.get(
            f"/api/v1/intelligence/recommendations/{laptop['id']}",
            headers=owner_h,
        ).json()
        assert any(r["related_object_id"] == charger["id"] for r in recs)

        dash = client.get(
            "/api/v1/dashboard",
            headers=owner_h,
            params={"household_id": hh_id},
        ).json()
        assert dash["total_objects"] == 5
        assert dash["items_needing_verification"] >= 1
    finally:
        unload_ml_models()
