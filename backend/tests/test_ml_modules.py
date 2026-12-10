"""Unit tests for Member 3 ML & Computer Vision modules (bboxes, crops, OCR redaction, FAISS, comparison)."""
from __future__ import annotations

import io
from pathlib import Path

import numpy as np
from PIL import Image
import pytest

from app.ml.comparison.change_detector import PriorObjectSnapshot, VisualChangeDetector
from app.ml.detection.categories import (
    expand_label_terms,
    format_display_label,
    map_label_to_category,
)
from app.ml.detection.crop_utils import (
    bytes_to_data_uri,
    compute_bbox_iou,
    encode_pil_image,
    extract_crop_bytes,
    extract_crop_image,
    load_pil_image,
    normalized_bbox_to_pixel_box,
    xyxy_to_normalized_bbox,
)
from app.ml.embeddings.text_embedder import build_object_semantic_text
from app.ml.ocr.redaction import classify_document_type, redact_sensitive_text
from app.ml.search.faiss_store import FAISSVectorStore


def _make_colored_jpeg(width: int = 200, height: int = 120, color: tuple[int, int, int] = (40, 120, 210)) -> bytes:
    img = Image.new("RGB", (width, height), color=color)
    return encode_pil_image(img, image_format="JPEG")


def test_bbox_normalization_clamping_and_iou() -> None:
    bbox = xyxy_to_normalized_bbox(-10, 20, 110, 140, image_width=200, image_height=120)
    assert bbox["x"] == 0.0
    assert 0.0 <= bbox["y"] <= 1.0
    assert 0.0 <= bbox["x"] + bbox["width"] <= 1.000001
    assert 0.0 <= bbox["y"] + bbox["height"] <= 1.000001

    px = normalized_bbox_to_pixel_box(bbox, image_width=200, image_height=120, padding_ratio=0.05)
    assert 0 <= px.x1 < px.x2 <= 200
    assert 0 <= px.y1 < px.y2 <= 120

    identical = compute_bbox_iou(bbox, bbox)
    assert identical == pytest.approx(1.0, abs=1e-5)

    disjoint = compute_bbox_iou(
        {"x": 0.0, "y": 0.0, "width": 0.2, "height": 0.2},
        {"x": 0.6, "y": 0.6, "width": 0.2, "height": 0.2},
    )
    assert disjoint == 0.0


def test_crop_extraction_and_data_uri() -> None:
    raw = _make_colored_jpeg(300, 200, (10, 200, 50))
    pil = load_pil_image(raw)
    bbox = {"x": 0.25, "y": 0.25, "width": 0.5, "height": 0.5}

    crop_img = extract_crop_image(pil, bbox, padding_ratio=0.0)
    assert crop_img.size == (150, 100)

    crop_bytes = extract_crop_bytes(raw, bbox, padding_ratio=0.04, image_format="JPEG")
    decoded = Image.open(io.BytesIO(crop_bytes))
    assert decoded.width >= 150
    assert decoded.height >= 100

    uri = bytes_to_data_uri(crop_bytes)
    assert uri.startswith("data:image/jpeg;base64,")


def test_category_mapping_and_synonyms() -> None:
    assert map_label_to_category("laptop") == "Electronics"
    assert map_label_to_category("cup") == "Kitchen & Dining"
    assert map_label_to_category("unmapped_xyz") == "Other"
    assert format_display_label("cell_phone") == "Cell Phone"

    phone_terms = expand_label_terms("cell phone")
    assert "smartphone" in phone_terms
    assert "mobile" in phone_terms


def test_semantic_text_builder() -> None:
    text = build_object_semantic_text(
        name="Anker 65W Charger",
        category="Chargers & Cables",
        color="Black",
        brand="Anker",
        tags=["usb-c", "laptop"],
        description="Fast GaN power brick",
        location_path="Home > Bedroom > Study Table > Drawer 1",
    )
    assert "Anker 65W Charger" in text
    assert "Black" in text
    assert "usb-c" in text
    assert "Drawer 1" in text


def test_ocr_redaction_and_document_classification() -> None:
    sample_warranty = (
        "LIMITED WARRANTY CARD\n"
        "Product: Dell Monitor S/N 99812AB\n"
        "Customer Email: jane.doe@example.com\n"
        "Phone: +1 (415) 555-0192\n"
        "Card: 4532 1488 0343 6467\n"
        "SSN: 123-45-6789\n"
        "CVV: 842\n"
        "Valid Until 2028"
    )
    redacted, fields = redact_sensitive_text(sample_warranty)
    assert "jane.doe@example.com" not in redacted
    assert "4532 1488 0343 6467" not in redacted
    assert "123-45-6789" not in redacted
    assert "842" not in redacted
    assert "email" in fields
    assert "credit_card" in fields
    assert "ssn" in fields
    assert "pin_or_cvv" in fields
    assert classify_document_type(sample_warranty) == "warranty"

    assert classify_document_type("SUPERMARKET RECEIPT\nSubtotal $12.50\nGrand Total $13.50") == "receipt"
    assert classify_document_type("ELECTRICITY BILL\nAmount Due: $84.20\nDue Date: 2026-12-30") == "bill"
    assert classify_document_type("MODEL: X200\nINPUT: 100-240V\nMADE IN JAPAN") == "label"


def test_faiss_persistence_household_isolation_and_object_id_integrity(tmp_path: Path) -> None:
    index_dir = tmp_path / "faiss_store"
    store = FAISSVectorStore(index_dir=index_dir, image_dim=4, text_dim=4)

    # Household A objects
    store.upsert_image_vector(object_id="obj-laptop", household_id="hh-a", vector=[1.0, 0.0, 0.0, 0.0], image_id="img1")
    store.upsert_image_vector(object_id="obj-mug", household_id="hh-a", vector=[0.0, 1.0, 0.0, 0.0], image_id="img2")
    store.upsert_text_vector(object_id="obj-laptop", household_id="hh-a", vector=[0.9, 0.1, 0.0, 0.0])

    # Household B object with identical vector to obj-laptop -> MUST NOT leak into hh-a search
    store.upsert_image_vector(object_id="obj-secret-b", household_id="hh-b", vector=[1.0, 0.0, 0.0, 0.0], image_id="img3")

    hits_a = store.search_by_image_vector("hh-a", [0.98, 0.02, 0.0, 0.0], top_k=5)
    assert hits_a[0][0] == "obj-laptop"
    assert all(obj_id != "obj-secret-b" for obj_id, _ in hits_a)

    # Update vector for obj-mug cleanly (should replace, not duplicate)
    store.upsert_image_vector(object_id="obj-mug", household_id="hh-a", vector=[0.0, 0.0, 1.0, 0.0], image_id="img2")
    assert store.image_index.total_vectors == 3

    # Reload from disk into a brand-new FAISSVectorStore instance
    reloaded = FAISSVectorStore(index_dir=index_dir)
    assert reloaded.image_index.total_vectors == 3
    assert reloaded.text_index.total_vectors == 1

    reloaded_hits = reloaded.search_by_image_vector("hh-a", [0.0, 0.0, 1.0, 0.0], top_k=5)
    assert reloaded_hits[0][0] == "obj-mug"
    assert reloaded_hits[0][1] == pytest.approx(1.0, abs=1e-3)

    # Reconstruct stored vector for visual comparison
    recon = reloaded.get_image_vector("obj-laptop")
    assert recon is not None
    assert np.allclose(recon, [1.0, 0.0, 0.0, 0.0], atol=1e-4)

    # Remove object and verify removal persists across reload
    removed = reloaded.remove_object("obj-laptop")
    assert removed["image_vectors_removed"] == 1
    assert removed["text_vectors_removed"] == 1

    reloaded_again = FAISSVectorStore(index_dir=index_dir)
    assert reloaded_again.get_image_vector("obj-laptop") is None
    assert reloaded_again.image_index.total_vectors == 2
    assert reloaded_again.text_index.total_vectors == 0


def test_visual_change_detection_matching_and_cross_location_move(tmp_path: Path) -> None:
    store = FAISSVectorStore(index_dir=tmp_path / "cmp_faiss", image_dim=4, text_dim=4)
    vec_laptop = [1.0, 0.0, 0.0, 0.0]
    vec_mug = [0.0, 1.0, 0.0, 0.0]
    vec_book = [0.0, 0.0, 1.0, 0.0]
    vec_headphones = [0.0, 0.0, 0.0, 1.0]

    # Store headphones in ANOTHER location ("Bedroom > Drawer 1")
    store.upsert_image_vector(object_id="obj-headphones", household_id="hh-1", vector=vec_headphones)

    prior_desk_objects = [
        PriorObjectSnapshot(
            object_id="obj-laptop",
            name="MacBook Pro Laptop",
            category="Electronics",
            tags=["laptop"],
            location_id="loc-desk",
            location_path="Home > Study Desk",
            bbox={"x": 0.1, "y": 0.2, "width": 0.4, "height": 0.3},
            image_vector=vec_laptop,
        ),
        PriorObjectSnapshot(
            object_id="obj-book",
            name="Algorithms Textbook",
            category="Books & Stationery",
            tags=["book"],
            location_id="loc-desk",
            location_path="Home > Study Desk",
            bbox={"x": 0.6, "y": 0.5, "width": 0.2, "height": 0.2},
            image_vector=vec_book,
        ),
    ]
    other_objects = {
        "obj-headphones": PriorObjectSnapshot(
            object_id="obj-headphones",
            name="Sony Headphones",
            category="Electronics",
            tags=["headphones"],
            location_id="loc-drawer",
            location_path="Home > Bedroom > Drawer 1",
            image_vector=vec_headphones,
        )
    }

    # New scan sees: Laptop (unchanged), Coffee Cup (added), Headphones (moved from Drawer 1!), Book missing
    detections = [
        {
            "detection_id": "d1",
            "label": "Laptop",
            "raw_label": "laptop",
            "category": "Electronics",
            "confidence": 0.94,
            "bbox": {"x": 0.11, "y": 0.21, "width": 0.39, "height": 0.30},
        },
        {
            "detection_id": "d2",
            "label": "Cup",
            "raw_label": "cup",
            "category": "Kitchen & Dining",
            "confidence": 0.87,
            "bbox": {"x": 0.7, "y": 0.1, "width": 0.15, "height": 0.2},
        },
        {
            "detection_id": "d3",
            "label": "Headphones",
            "raw_label": "headphones",
            "category": "Electronics",
            "confidence": 0.89,
            "bbox": {"x": 0.4, "y": 0.6, "width": 0.2, "height": 0.2},
        },
    ]

    comparator = VisualChangeDetector(vector_store=store)
    report = comparator.match_detections(
        detections=detections,
        detection_image_vectors=[vec_laptop, vec_mug, vec_headphones],
        prior_objects=prior_desk_objects,
        location_id="loc-desk",
        location_path="Home > Study Desk",
        household_id="hh-1",
        other_household_objects=other_objects,
    )

    assert report["summary"]["unchanged_count"] == 1
    assert report["summary"]["added_count"] == 1
    assert report["summary"]["moved_count"] == 1
    assert report["summary"]["missing_count"] == 1

    by_type = {item["change_type"]: item for item in report["items"]}
    assert by_type["unchanged"]["existing_object_id"] == "obj-laptop"
    assert by_type["added"]["detected_label"] == "Cup"
    assert by_type["possibly_moved"]["existing_object_id"] == "obj-headphones"
    assert by_type["missing"]["existing_object_id"] == "obj-book"
    assert "not removed automatically" in by_type["missing"]["note"].lower()
