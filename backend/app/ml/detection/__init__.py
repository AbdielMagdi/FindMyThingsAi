"""Object detection & crop extraction submodules."""
from app.ml.detection.categories import (
    expand_label_terms,
    format_display_label,
    map_label_to_category,
)
from app.ml.detection.crop_utils import (
    PixelBox,
    bytes_to_data_uri,
    compute_bbox_iou,
    encode_pil_image,
    extract_crop_bytes,
    extract_crop_image,
    load_pil_image,
    normalized_bbox_to_pixel_box,
    xyxy_to_normalized_bbox,
)
from app.ml.detection.yolo_detector import YOLOObjectDetector, detect_objects_in_image

__all__ = [
    "PixelBox",
    "YOLOObjectDetector",
    "bytes_to_data_uri",
    "compute_bbox_iou",
    "detect_objects_in_image",
    "encode_pil_image",
    "expand_label_terms",
    "extract_crop_bytes",
    "extract_crop_image",
    "format_display_label",
    "load_pil_image",
    "map_label_to_category",
    "normalized_bbox_to_pixel_box",
    "xyxy_to_normalized_bbox",
]
