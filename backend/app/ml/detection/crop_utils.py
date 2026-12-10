"""Bounding box utilities and object crop extraction for computer vision pipelines."""
from __future__ import annotations

import base64
from dataclasses import dataclass
import io
from typing import Any

from PIL import Image, ImageOps


@dataclass(frozen=True)
class PixelBox:
    """Absolute pixel bounding box [x1, y1, x2, y2]."""

    x1: int
    y1: int
    x2: int
    y2: int

    @property
    def width(self) -> int:
        return max(0, self.x2 - self.x1)

    @property
    def height(self) -> int:
        return max(0, self.y2 - self.y1)

    @property
    def area(self) -> int:
        return self.width * self.height

    def to_dict(self) -> dict[str, int]:
        return {"x1": self.x1, "y1": self.y1, "x2": self.x2, "y2": self.y2}


def load_pil_image(image_input: bytes | Image.Image) -> Image.Image:
    """Decode raw image bytes (or copy a PIL Image) with EXIF orientation applied as RGB."""
    if isinstance(image_input, Image.Image):
        img = ImageOps.exif_transpose(image_input)
        return img.convert("RGB")
    if not image_input:
        raise ValueError("Image payload is empty.")
    try:
        with Image.open(io.BytesIO(image_input)) as opened:
            transposed = ImageOps.exif_transpose(opened)
            return transposed.convert("RGB")
    except Exception as exc:
        raise ValueError(f"Unable to decode image bytes: {exc}") from exc


def xyxy_to_normalized_bbox(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    image_width: int,
    image_height: int,
) -> dict[str, float]:
    """Convert pixel [x1, y1, x2, y2] to normalized {x, y, width, height} in [0.0, 1.0]."""
    if image_width <= 0 or image_height <= 0:
        raise ValueError("Image dimensions must be positive.")

    cx1 = max(0.0, min(float(image_width), float(x1)))
    cy1 = max(0.0, min(float(image_height), float(y1)))
    cx2 = max(cx1, min(float(image_width), float(x2)))
    cy2 = max(cy1, min(float(image_height), float(y2)))

    x = cx1 / image_width
    y = cy1 / image_height
    w = (cx2 - cx1) / image_width
    h = (cy2 - cy1) / image_height

    # Clamp cleanly to [0, 1] to satisfy Pydantic BoundingBox constraints
    return {
        "x": round(max(0.0, min(1.0, x)), 6),
        "y": round(max(0.0, min(1.0, y)), 6),
        "width": round(max(0.0, min(1.0 - x, w)), 6),
        "height": round(max(0.0, min(1.0 - y, h)), 6),
    }


def normalized_bbox_to_pixel_box(
    bbox: dict[str, float],
    image_width: int,
    image_height: int,
    padding_ratio: float = 0.0,
) -> PixelBox:
    """Convert normalized {x, y, width, height} to clamped PixelBox with optional margin."""
    x = float(bbox.get("x", 0.0))
    y = float(bbox.get("y", 0.0))
    w = float(bbox.get("width", 0.0))
    h = float(bbox.get("height", 0.0))

    pad_x = w * max(0.0, padding_ratio)
    pad_y = h * max(0.0, padding_ratio)

    nx1 = max(0.0, x - pad_x)
    ny1 = max(0.0, y - pad_y)
    nx2 = min(1.0, x + w + pad_x)
    ny2 = min(1.0, y + h + pad_y)

    px1 = int(round(nx1 * image_width))
    py1 = int(round(ny1 * image_height))
    px2 = max(px1 + 1, min(image_width, int(round(nx2 * image_width))))
    py2 = max(py1 + 1, min(image_height, int(round(ny2 * image_height))))
    px1 = min(px1, image_width - 1)
    py1 = min(py1, image_height - 1)
    return PixelBox(x1=px1, y1=py1, x2=px2, y2=py2)


def extract_crop_image(
    image: Image.Image,
    bbox: dict[str, float],
    *,
    padding_ratio: float = 0.04,
) -> Image.Image:
    """Extract a PIL RGB crop from `image` using a normalized bounding box."""
    w, h = image.size
    box = normalized_bbox_to_pixel_box(bbox, w, h, padding_ratio=padding_ratio)
    return image.crop((box.x1, box.y1, box.x2, box.y2)).copy()


def encode_pil_image(
    image: Image.Image,
    *,
    image_format: str = "JPEG",
    quality: int = 90,
) -> bytes:
    """Encode a PIL image to compressed bytes."""
    buf = io.BytesIO()
    fmt = image_format.upper()
    save_kwargs: dict[str, Any] = {}
    if fmt in {"JPEG", "JPG"}:
        fmt = "JPEG"
        save_kwargs["quality"] = quality
        save_kwargs["optimize"] = True
        if image.mode != "RGB":
            image = image.convert("RGB")
    image.save(buf, format=fmt, **save_kwargs)
    return buf.getvalue()


def extract_crop_bytes(
    image_input: bytes | Image.Image,
    bbox: dict[str, float],
    *,
    padding_ratio: float = 0.04,
    image_format: str = "JPEG",
    quality: int = 90,
) -> bytes:
    """Extract an object crop directly as encoded image bytes."""
    img = load_pil_image(image_input)
    crop = extract_crop_image(img, bbox, padding_ratio=padding_ratio)
    return encode_pil_image(crop, image_format=image_format, quality=quality)


def bytes_to_data_uri(image_bytes: bytes, mime_type: str = "image/jpeg") -> str:
    """Encode image bytes as a base64 data URI for JSON-compatible transport."""
    b64 = base64.b64encode(image_bytes).decode("ascii")
    return f"data:{mime_type};base64,{b64}"


def compute_bbox_iou(box_a: dict[str, float] | None, box_b: dict[str, float] | None) -> float:
    """Compute Intersection-over-Union (IoU) in [0.0, 1.0] for two normalized bboxes."""
    if not box_a or not box_b:
        return 0.0

    ax1 = float(box_a.get("x", 0.0))
    ay1 = float(box_a.get("y", 0.0))
    ax2 = ax1 + float(box_a.get("width", 0.0))
    ay2 = ay1 + float(box_a.get("height", 0.0))

    bx1 = float(box_b.get("x", 0.0))
    by1 = float(box_b.get("y", 0.0))
    bx2 = bx1 + float(box_b.get("width", 0.0))
    by2 = by1 + float(box_b.get("height", 0.0))

    ix1 = max(ax1, bx1)
    iy1 = max(ay1, by1)
    ix2 = min(ax2, bx2)
    iy2 = min(ay2, by2)

    inter_w = max(0.0, ix2 - ix1)
    inter_h = max(0.0, iy2 - iy1)
    inter_area = inter_w * inter_h
    if inter_area <= 0.0:
        return 0.0

    area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    union = area_a + area_b - inter_area
    if union <= 0.0:
        return 0.0
    return max(0.0, min(1.0, inter_area / union))
