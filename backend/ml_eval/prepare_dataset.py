"""Prepare a small, reproducible household image dataset for Member 3 ML evaluation.

Downloads open-license household object photographs (COCO/Wikimedia public samples),
creates clean document/warranty/receipt/label test images for EasyOCR + PII redaction,
and builds before/after composite shelf scenes for Visual Change Detection evaluation.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
from PIL import Image, ImageDraw, ImageFont

EVAL_DIR = Path(__file__).resolve().parent
DATASET_DIR = EVAL_DIR / "dataset"
IMAGES_DIR = DATASET_DIR / "images"
DOCS_DIR = DATASET_DIR / "documents"
SCENES_DIR = DATASET_DIR / "scenes"

# Open COCO 2017 validation images (CC-BY / Flickr public COCO benchmark URLs)
# Each contains common household items present in COCO 80 classes.
HOUSEHOLD_SAMPLES: list[dict[str, Any]] = [
    {
        "id": "hh_laptop_desk",
        "filename": "laptop_desk.jpg",
        "url": "http://images.cocodataset.org/val2017/000000037777.jpg",
        "name": "Kitchen Dining Setup",
        "category": "Kitchen & Dining",
        "location": "Home > Kitchen > Countertop",
        "expected_labels": ["bottle", "cup", "bowl", "oven", "microwave", "refrigerator", "sink", "chair", "dining table"],
        "text_queries": [
            "kitchen counter with microwave and bottles",
            "where are the kitchen cups and bowls",
        ],
    },
    {
        "id": "hh_workspace_laptop",
        "filename": "workspace_laptop.jpg",
        "url": "http://images.cocodataset.org/val2017/000000397133.jpg",
        "name": "Kitchen Counter Utensils",
        "category": "Kitchen & Dining",
        "location": "Home > Kitchen > Storage Cabinet",
        "expected_labels": ["bottle", "bowl", "cup", "knife", "spoon", "oven", "person"],
        "text_queries": [
            "kitchen bowls bottles and cooking utensils",
            "where did I keep the kitchen bowls",
        ],
    },
    {
        "id": "hh_living_room_couch",
        "filename": "living_room.jpg",
        "url": "http://images.cocodataset.org/val2017/000000000139.jpg",
        "name": "Living Room TV and Potted Plants",
        "category": "Electronics",
        "location": "Home > Living Room",
        "expected_labels": ["tv", "chair", "potted plant", "vase", "clock", "dining table", "microwave"],
        "text_queries": [
            "living room television screen and indoor plants",
            "find the potted plant and vase in the living room",
        ],
    },
    {
        "id": "hh_bedroom_workspace",
        "filename": "desk_computer.jpg",
        "url": "http://images.cocodataset.org/val2017/000000000785.jpg",
        "name": "Outdoor Gear Skis",
        "category": "Sports & Outdoors",
        "location": "Home > Garage > Gear Rack",
        "expected_labels": ["person", "skis"],
        "text_queries": [
            "winter skis sports equipment",
            "where are my snow skis",
        ],
    },
    {
        "id": "hh_teddy_toys",
        "filename": "teddy_shelf.jpg",
        "url": "http://images.cocodataset.org/val2017/000000000802.jpg",
        "name": "Kitchen Refrigerator",
        "category": "Kitchen Appliances",
        "location": "Home > Kitchen",
        "expected_labels": ["refrigerator", "oven"],
        "text_queries": [
            "white refrigerator appliance in kitchen",
            "kitchen fridge",
        ],
    },
    {
        "id": "hh_desk_electronics",
        "filename": "study_laptop.jpg",
        "url": "http://images.cocodataset.org/val2017/000000001584.jpg",
        "name": "City Bus Travel Photo",
        "category": "Other",
        "location": "Home > Study Table > Photo Drawer",
        "expected_labels": ["bus", "person"],
        "text_queries": [
            "double decker red bus on street",
            "city bus photo",
        ],
    },
    {
        "id": "hh_books_clock",
        "filename": "desk_clock.jpg",
        "url": "http://images.cocodataset.org/val2017/000000002153.jpg",
        "name": "Baseball Bat Sports Gear",
        "category": "Sports & Outdoors",
        "location": "Home > Bedroom > Closet",
        "expected_labels": ["baseball bat", "person", "baseball glove"],
        "text_queries": [
            "baseball bat and glove",
            "sports equipment baseball",
        ],
    },
    {
        "id": "hh_office_laptop",
        "filename": "office_laptop.jpg",
        "url": "http://images.cocodataset.org/val2017/000000006818.jpg",
        "name": "Bathroom Sink Mirror",
        "category": "Home & Decor",
        "location": "Home > Bathroom",
        "expected_labels": ["toilet", "sink", "bottle"],
        "text_queries": [
            "bathroom sink and toiletries",
            "bathroom toilet",
        ],
    },
    {
        "id": "hh_pizza_dining",
        "filename": "coffee_cup_laptop.jpg",
        "url": "http://images.cocodataset.org/val2017/000000018150.jpg",
        "name": "Kitchen Pizza Box and Dining",
        "category": "Kitchen & Dining",
        "location": "Home > Kitchen > Dining Table",
        "expected_labels": ["pizza", "person"],
        "text_queries": [
            "pizza food on dining table",
            "where is the leftover pizza",
        ],
    },
    {
        "id": "hh_formal_necktie",
        "filename": "backpack_suitcase.jpg",
        "url": "http://images.cocodataset.org/val2017/000000025393.jpg",
        "name": "Formal Necktie Wardrobe",
        "category": "Clothing & Accessories",
        "location": "Home > Bedroom > Wardrobe > Top Shelf",
        "expected_labels": ["tie", "person", "car"],
        "text_queries": [
            "formal necktie and suit outfit",
            "where did I keep my necktie",
        ],
    },
]

DOCUMENT_SAMPLES: list[dict[str, Any]] = [
    {
        "id": "doc_warranty",
        "filename": "warranty_card.png",
        "expected_type": "warranty",
        "lines": [
            "LIMITED WARRANTY CERTIFICATE",
            "Product: Anker 65W USB-C Charger",
            "Serial Number: SN-884210",
            "Valid Until: December 2028",
            "Owner Email: alex.home@example.com",
            "Support Phone: 415-555-0148",
        ],
        "expected_keywords": ["WARRANTY", "Anker", "65W", "2028"],
        "expected_redacted_fields": ["email", "phone"],
    },
    {
        "id": "doc_receipt",
        "filename": "store_receipt.png",
        "expected_type": "receipt",
        "lines": [
            "METRO HARDWARE RECEIPT",
            "Item: Precision Screwdriver Set",
            "Subtotal: $24.00",
            "Grand Total: $25.92",
            "Card: 4532 1488 0343 6467",
            "Thank you for shopping",
        ],
        "expected_keywords": ["RECEIPT", "Screwdriver", "Subtotal", "Total"],
        "expected_redacted_fields": ["credit_card"],
    },
    {
        "id": "doc_bill",
        "filename": "utility_bill.png",
        "expected_type": "bill",
        "lines": [
            "CITY ELECTRICITY BILL",
            "Tax Invoice #INV-2026-11",
            "Amount Due: $78.50",
            "Due Date: 2026-12-28",
            "Account No: ACCT-99887766",
        ],
        "expected_keywords": ["ELECTRICITY", "BILL", "Invoice", "Amount"],
        "expected_redacted_fields": ["bank_account"],
    },
    {
        "id": "doc_label",
        "filename": "product_label.png",
        "expected_type": "label",
        "lines": [
            "MODEL: WH-1000XM5",
            "INPUT: 5V DC 1.5A",
            "MADE IN MALAYSIA",
            "BATCH: 2026-B4",
        ],
        "expected_keywords": ["MODEL", "INPUT", "MALAYSIA"],
        "expected_redacted_fields": [],
    },
]


def _load_font(size: int = 28) -> ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/consola.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for font_path in candidates:
        if Path(font_path).is_file():
            return ImageFont.truetype(font_path, size=size)
    return ImageFont.load_default()


def _render_document_image(lines: list[str], out_path: Path) -> None:
    width = 960
    line_height = 58
    height = max(360, 120 + len(lines) * line_height)
    img = Image.new("RGB", (width, height), color=(252, 252, 250))
    draw = ImageDraw.Draw(img)

    # Border for realistic document scan framing
    draw.rectangle([24, 24, width - 24, height - 24], outline=(180, 185, 195), width=3)

    title_font = _load_font(34)
    body_font = _load_font(28)

    y = 56
    for idx, line in enumerate(lines):
        font = title_font if idx == 0 else body_font
        draw.text((54, y), line, fill=(20, 24, 30), font=font)
        y += line_height

    img.save(out_path, format="PNG")


def _download_image(url: str, out_path: Path) -> bool:
    if out_path.is_file() and out_path.stat().st_size > 2048:
        return True
    try:
        resp = httpx.get(url, follow_redirects=True, timeout=25.0)
        if resp.status_code == 200 and len(resp.content) > 2048:
            out_path.write_bytes(resp.content)
            return True
    except Exception as exc:
        print(f"Warning: could not download {url}: {exc}")
    return False


def _create_before_after_scenes(available_images: list[Path]) -> dict[str, Any] | None:
    """Create a 2-tile BEFORE shelf photo and a modified AFTER shelf photo from real photos."""
    if len(available_images) < 3:
        return None
    img_a = Image.open(available_images[0]).convert("RGB").resize((420, 320))
    img_b = Image.open(available_images[1]).convert("RGB").resize((420, 320))
    img_c = Image.open(available_images[2]).convert("RGB").resize((420, 320))

    before = Image.new("RGB", (880, 360), color=(240, 240, 240))
    before.paste(img_a, (15, 20))
    before.paste(img_b, (445, 20))
    before_path = SCENES_DIR / "shelf_before.jpg"
    before.save(before_path, format="JPEG", quality=92)

    # After scene keeps img_a (unchanged), removes img_b (missing), adds img_c (added)
    after = Image.new("RGB", (880, 360), color=(240, 240, 240))
    after.paste(img_a, (15, 20))
    after.paste(img_c, (445, 20))
    after_path = SCENES_DIR / "shelf_after.jpg"
    after.save(after_path, format="JPEG", quality=92)

    return {
        "before_image": str(before_path.relative_to(DATASET_DIR).as_posix()),
        "after_image": str(after_path.relative_to(DATASET_DIR).as_posix()),
        "kept_source": available_images[0].name,
        "removed_source": available_images[1].name,
        "added_source": available_images[2].name,
    }


def prepare_dataset() -> dict[str, Any]:
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    SCENES_DIR.mkdir(parents=True, exist_ok=True)

    downloaded_items: list[dict[str, Any]] = []
    available_paths: list[Path] = []
    for sample in HOUSEHOLD_SAMPLES:
        target = IMAGES_DIR / sample["filename"]
        if _download_image(sample["url"], target):
            item = dict(sample)
            item["relative_path"] = f"images/{sample['filename']}"
            downloaded_items.append(item)
            available_paths.append(target)

    doc_items: list[dict[str, Any]] = []
    for doc in DOCUMENT_SAMPLES:
        target = DOCS_DIR / doc["filename"]
        _render_document_image(doc["lines"], target)
        item = dict(doc)
        item["relative_path"] = f"documents/{doc['filename']}"
        doc_items.append(item)

    scene_info = _create_before_after_scenes(available_paths)

    manifest = {
        "name": "FindMyThings AI Member 3 Household Evaluation Dataset",
        "household_images": downloaded_items,
        "documents": doc_items,
        "comparison_scene": scene_info,
    }
    manifest_path = DATASET_DIR / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(
        f"Prepared dataset: {len(downloaded_items)} household photos, "
        f"{len(doc_items)} document scans, comparison_scene={scene_info is not None}."
    )
    return manifest


if __name__ == "__main__":
    prepare_dataset()
