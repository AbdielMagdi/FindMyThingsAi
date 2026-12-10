"""Household category taxonomy & COCO label normalization for YOLO detections."""

# Maps standard COCO / OpenImages class names to user-friendly FindMyThings categories.
LABEL_TO_CATEGORY: dict[str, str] = {
    # Electronics
    "laptop": "Electronics",
    "cell phone": "Electronics",
    "tv": "Electronics",
    "remote": "Electronics",
    "keyboard": "Electronics",
    "mouse": "Electronics",
    "microwave": "Kitchen Appliances",
    "oven": "Kitchen Appliances",
    "toaster": "Kitchen Appliances",
    "refrigerator": "Kitchen Appliances",
    "clock": "Electronics",
    "hair drier": "Personal Care",
    # Kitchen & Dining
    "bottle": "Kitchen & Dining",
    "wine glass": "Kitchen & Dining",
    "cup": "Kitchen & Dining",
    "fork": "Kitchen & Dining",
    "knife": "Kitchen & Dining",
    "spoon": "Kitchen & Dining",
    "bowl": "Kitchen & Dining",
    "banana": "Groceries",
    "apple": "Groceries",
    "orange": "Groceries",
    # Bags & Accessories
    "backpack": "Bags & Accessories",
    "umbrella": "Bags & Accessories",
    "handbag": "Bags & Accessories",
    "tie": "Clothing & Accessories",
    "suitcase": "Bags & Accessories",
    # Books & Stationery
    "book": "Books & Stationery",
    "scissors": "Tools & Stationery",
    # Personal Care
    "toothbrush": "Personal Care",
    # Home & Decor
    "potted plant": "Home & Decor",
    "vase": "Home & Decor",
    "teddy bear": "Toys & Hobbies",
    "chair": "Furniture",
    "couch": "Furniture",
    "bed": "Furniture",
    "dining table": "Furniture",
    # Sports & Outdoors
    "sports ball": "Sports & Outdoors",
    "frisbee": "Sports & Outdoors",
    "baseball bat": "Sports & Outdoors",
    "baseball glove": "Sports & Outdoors",
    "skateboard": "Sports & Outdoors",
    "tennis racket": "Sports & Outdoors",
    "bicycle": "Sports & Outdoors",
}

# Semantic synonym groups used during detection-to-inventory matching.
HOUSEHOLD_SYNONYMS: dict[str, set[str]] = {
    "cell phone": {"phone", "smartphone", "mobile", "iphone", "android", "handset"},
    "laptop": {"notebook", "macbook", "computer", "ultrabook", "chromebook"},
    "cup": {"mug", "coffee mug", "teacup", "tumbler", "glass"},
    "bottle": {"water bottle", "flask", "thermos", "tumbler"},
    "backpack": {"bag", "rucksack", "school bag", "laptop bag", "daypack"},
    "handbag": {"purse", "tote", "bag", "clutch"},
    "book": {"notebook", "novel", "journal", "diary", "textbook", "manual"},
    "remote": {"remote control", "controller", "tv remote"},
    "mouse": {"computer mouse", "wireless mouse"},
    "keyboard": {"mechanical keyboard", "wireless keyboard"},
    "scissors": {"shears", "craft scissors"},
    "suitcase": {"luggage", "trolley bag", "travel bag"},
    "clock": {"alarm clock", "watch", "wall clock"},
    "toothbrush": {"brush", "electric toothbrush"},
    "hair drier": {"hair dryer", "blow dryer"},
}


def map_label_to_category(raw_label: str) -> str:
    """Map a YOLO raw class label to a household inventory category."""
    key = raw_label.strip().lower()
    return LABEL_TO_CATEGORY.get(key, "Other")


def format_display_label(raw_label: str) -> str:
    """Convert raw model class name (e.g., 'cell phone') to clean title case."""
    cleaned = raw_label.strip().replace("_", " ")
    if not cleaned:
        return "Unknown Object"
    return " ".join(word.capitalize() for word in cleaned.split())


def expand_label_terms(label: str) -> set[str]:
    """Return lowercase tokens + domain synonyms for robust matching."""
    norm = label.strip().lower()
    terms: set[str] = {norm}
    terms.update(part for part in norm.replace("-", " ").split() if len(part) > 1)
    if norm in HOUSEHOLD_SYNONYMS:
        terms.update(HOUSEHOLD_SYNONYMS[norm])
    for canonical, syns in HOUSEHOLD_SYNONYMS.items():
        if norm in syns:
            terms.add(canonical)
            terms.update(syns)
    return terms
