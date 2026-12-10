"""Visual inventory change detection & multi-signal detection matching (Member 3)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import math
from pathlib import Path
from typing import Any
import uuid

import numpy as np
from PIL import Image
from scipy.optimize import linear_sum_assignment

from app.ml.config import get_ml_settings
from app.ml.detection.categories import expand_label_terms
from app.ml.detection.crop_utils import compute_bbox_iou, extract_crop_bytes, load_pil_image
from app.ml.detection.yolo_detector import YOLOObjectDetector
from app.ml.embeddings.clip_embedder import CLIPEmbedder
from app.ml.embeddings.text_embedder import SentenceTransformerEmbedder
from app.ml.search.faiss_store import FAISSVectorStore


@dataclass
class PriorObjectSnapshot:
    """Lightweight representation of a previously registered object at a storage location."""

    object_id: str
    name: str
    category: str = "Other"
    tags: list[str] = field(default_factory=list)
    location_id: str = ""
    location_path: str = ""
    bbox: dict[str, float] | None = None
    image_vector: list[float] | None = None
    text_vector: list[float] | None = None


def _cosine_sim(vec_a: list[float] | None, vec_b: list[float] | None) -> float | None:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return None
    a = np.asarray(vec_a, dtype=np.float32)
    b = np.asarray(vec_b, dtype=np.float32)
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom == 0.0:
        return None
    return max(0.0, min(1.0, float(np.dot(a, b) / denom)))


def _lexical_label_similarity(detected_label: str, detected_category: str, obj: PriorObjectSnapshot) -> float:
    """Compute synonym-aware lexical similarity in [0.0, 1.0] between a YOLO label and an object."""
    det_terms = expand_label_terms(detected_label)
    obj_terms: set[str] = set()
    obj_terms.update(expand_label_terms(obj.name))
    for tag in obj.tags:
        obj_terms.update(expand_label_terms(tag))

    if not det_terms or not obj_terms:
        return 0.0

    # Exact phrase inclusion (e.g., "laptop" in "MacBook Pro Laptop")
    det_norm = detected_label.strip().lower()
    obj_name_norm = obj.name.strip().lower()
    if det_norm and (det_norm in obj_name_norm or obj_name_norm in det_norm):
        return 0.95

    overlap = det_terms & obj_terms
    if overlap:
        jaccard = len(overlap) / max(1, len(det_terms | obj_terms))
        return round(min(0.92, 0.55 + 0.45 * jaccard), 4)

    # Weak category-only fallback
    if detected_category.strip().lower() == obj.category.strip().lower() and detected_category != "Other":
        return 0.25
    return 0.0


def _spatial_similarity(box_a: dict[str, float] | None, box_b: dict[str, float] | None) -> float | None:
    """Combine IoU and normalized center proximity when both bounding boxes exist."""
    if not box_a or not box_b:
        return None
    iou = compute_bbox_iou(box_a, box_b)
    ax = float(box_a["x"]) + float(box_a["width"]) / 2.0
    ay = float(box_a["y"]) + float(box_a["height"]) / 2.0
    bx = float(box_b["x"]) + float(box_b["width"]) / 2.0
    by = float(box_b["y"]) + float(box_b["height"]) / 2.0
    dist = math.hypot(ax - bx, ay - by)
    center_prox = max(0.0, 1.0 - dist / 0.85)
    return round(0.65 * iou + 0.35 * center_prox, 4)


class VisualChangeDetector:
    """Compares a new storage-area scan against prior location objects & detects additions, missing, and moves.

    Strictly follows Module 6 rules:
    - Never automatically deletes missing items.
    - Reports `unchanged`, `added`, `missing`, and `possibly_moved` items for user confirmation.
    """

    def __init__(
        self,
        *,
        detector: YOLOObjectDetector | None = None,
        clip_embedder: CLIPEmbedder | None = None,
        text_embedder: SentenceTransformerEmbedder | None = None,
        vector_store: FAISSVectorStore | None = None,
        match_threshold: float | None = None,
        cross_location_threshold: float | None = None,
    ) -> None:
        settings = get_ml_settings()
        self.detector = detector
        self.clip_embedder = clip_embedder
        self.text_embedder = text_embedder
        self.vector_store = vector_store
        self.match_threshold = (
            match_threshold
            if match_threshold is not None
            else settings.ML_COMPARE_MATCH_THRESHOLD
        )
        self.cross_location_threshold = (
            cross_location_threshold
            if cross_location_threshold is not None
            else settings.ML_COMPARE_CROSS_LOCATION_THRESHOLD
        )

    def compare_image_against_objects(
        self,
        *,
        new_image: bytes | Image.Image | str | Path,
        location_id: str,
        location_path: str,
        prior_objects: list[PriorObjectSnapshot],
        household_id: str | None = None,
        other_household_objects: dict[str, PriorObjectSnapshot] | None = None,
        detections_override: list[dict[str, Any]] | None = None,
        conf_threshold: float | None = None,
    ) -> dict[str, Any]:
        """Run YOLO detection on `new_image` and match detections against `prior_objects`."""
        if isinstance(new_image, (str, Path)):
            pil_image = load_pil_image(Path(new_image).read_bytes())
        else:
            pil_image = load_pil_image(new_image)

        if detections_override is not None:
            detections = detections_override
            model_name = "precomputed"
        else:
            if self.detector is None:
                raise RuntimeError("YOLOObjectDetector is required for visual comparison.")
            det_out = self.detector.detect(pil_image, conf_threshold=conf_threshold)
            detections = det_out["detections"]
            model_name = det_out["model_name"]

        # Extract CLIP embeddings for each detected object crop when CLIP is available
        det_image_vecs: list[list[float] | None] = [None] * len(detections)
        if self.clip_embedder is not None and detections:
            crops: list[bytes] = [
                extract_crop_bytes(pil_image, det["bbox"], padding_ratio=0.04)
                for det in detections
            ]
            det_image_vecs = self.clip_embedder.embed_images_batch(crops)

        # Optional semantic label embeddings for detections
        det_text_vecs: list[list[float] | None] = [None] * len(detections)
        if self.text_embedder is not None and detections:
            det_texts = [f"{d['label']} ({d.get('category', 'Other')})" for d in detections]
            det_text_vecs = self.text_embedder.embed_texts_batch(det_texts)

        # Hydrate prior object vectors from FAISS store when not explicitly passed
        hydrated_priors: list[PriorObjectSnapshot] = []
        for obj in prior_objects:
            img_vec = obj.image_vector
            txt_vec = obj.text_vector
            if self.vector_store is not None:
                if img_vec is None:
                    img_vec = self.vector_store.get_image_vector(obj.object_id)
                if txt_vec is None:
                    txt_vec = self.vector_store.get_text_vector(obj.object_id)
            if txt_vec is None and self.text_embedder is not None:
                txt_vec = self.text_embedder.embed_text(
                    f"{obj.name} ({obj.category}) {' '.join(obj.tags)}".strip()
                )
            hydrated_priors.append(
                PriorObjectSnapshot(
                    object_id=obj.object_id,
                    name=obj.name,
                    category=obj.category,
                    tags=list(obj.tags),
                    location_id=obj.location_id or location_id,
                    location_path=obj.location_path or location_path,
                    bbox=obj.bbox,
                    image_vector=img_vec,
                    text_vector=txt_vec,
                )
            )

        return self.match_detections(
            detections=detections,
            detection_image_vectors=det_image_vecs,
            detection_text_vectors=det_text_vecs,
            prior_objects=hydrated_priors,
            location_id=location_id,
            location_path=location_path,
            household_id=household_id,
            other_household_objects=other_household_objects,
            model_name=model_name,
        )

    def match_detections(
        self,
        *,
        detections: list[dict[str, Any]],
        prior_objects: list[PriorObjectSnapshot],
        location_id: str,
        location_path: str,
        detection_image_vectors: list[list[float] | None] | None = None,
        detection_text_vectors: list[list[float] | None] | None = None,
        household_id: str | None = None,
        other_household_objects: dict[str, PriorObjectSnapshot] | None = None,
        model_name: str = "yolo",
    ) -> dict[str, Any]:
        """Match new detections to prior location objects via optimal bipartite assignment."""
        n_det = len(detections)
        n_prior = len(prior_objects)
        det_img_vecs = detection_image_vectors or [None] * n_det
        det_txt_vecs = detection_text_vectors or [None] * n_det

        matched_det_indices: set[int] = set()
        matched_prior_indices: set[int] = set()
        items: list[dict[str, Any]] = []

        if n_det > 0 and n_prior > 0:
            sim_matrix = np.zeros((n_det, n_prior), dtype=np.float32)
            for i, det in enumerate(detections):
                for j, obj in enumerate(prior_objects):
                    sim_matrix[i, j] = self._pair_similarity(
                        det=det,
                        det_img_vec=det_img_vecs[i],
                        det_txt_vec=det_txt_vecs[i],
                        obj=obj,
                    )

            # Maximize similarity == minimize (1.0 - similarity)
            row_ind, col_ind = linear_sum_assignment(1.0 - sim_matrix)
            for r, c in zip(row_ind.tolist(), col_ind.tolist()):
                score = float(sim_matrix[r, c])
                if score >= self.match_threshold:
                    matched_det_indices.add(r)
                    matched_prior_indices.add(c)
                    det = detections[r]
                    obj = prior_objects[c]
                    items.append(
                        {
                            "temp_id": f"cmp-unchanged-{uuid.uuid4().hex[:8]}",
                            "change_type": "unchanged",
                            "detected_label": det.get("label"),
                            "confidence": det.get("confidence"),
                            "bbox": det.get("bbox"),
                            "existing_object_id": obj.object_id,
                            "match_score": round(score, 4),
                            "suggested_location_id": location_id,
                            "suggested_location_path": location_path,
                            "note": (
                                f"Re-detected '{obj.name}' as '{det.get('label')}' "
                                f"(match score {score:.2f}). Confirm to refresh verification timestamp."
                            ),
                        }
                    )

        # Unmatched detections -> check if possibly moved from another household location, else 'added'
        prior_id_set = {obj.object_id for obj in prior_objects}
        for i, det in enumerate(detections):
            if i in matched_det_indices:
                continue

            moved_candidate = self._find_cross_location_match(
                det=det,
                det_img_vec=det_img_vecs[i],
                household_id=household_id,
                exclude_ids=prior_id_set,
                other_household_objects=other_household_objects,
            )
            if moved_candidate is not None:
                cand_obj, cand_score = moved_candidate
                items.append(
                    {
                        "temp_id": f"cmp-moved-{uuid.uuid4().hex[:8]}",
                        "change_type": "possibly_moved",
                        "detected_label": det.get("label"),
                        "confidence": det.get("confidence"),
                        "bbox": det.get("bbox"),
                        "existing_object_id": cand_obj.object_id,
                        "match_score": round(cand_score, 4),
                        "suggested_location_id": location_id,
                        "suggested_location_path": location_path,
                        "note": (
                            f"Detected '{det.get('label')}' visually resembles '{cand_obj.name}' "
                            f"(previously at {cand_obj.location_path or 'another location'}, "
                            f"similarity {cand_score:.2f}). Confirm if it moved here."
                        ),
                    }
                )
            else:
                items.append(
                    {
                        "temp_id": f"cmp-added-{uuid.uuid4().hex[:8]}",
                        "change_type": "added",
                        "detected_label": det.get("label"),
                        "category": det.get("category", "Other"),
                        "confidence": det.get("confidence"),
                        "bbox": det.get("bbox"),
                        "existing_object_id": None,
                        "match_score": None,
                        "suggested_location_id": location_id,
                        "suggested_location_path": location_path,
                        "note": (
                            f"Newly detected '{det.get('label')}' not previously registered at "
                            f"{location_path}. Confirm to add to inventory."
                        ),
                    }
                )

        # Unmatched prior objects -> 'missing' (never auto-deleted!)
        for j, obj in enumerate(prior_objects):
            if j in matched_prior_indices:
                continue
            items.append(
                {
                    "temp_id": f"cmp-missing-{uuid.uuid4().hex[:8]}",
                    "change_type": "missing",
                    "detected_label": None,
                    "confidence": None,
                    "bbox": obj.bbox,
                    "existing_object_id": obj.object_id,
                    "match_score": 0.0,
                    "suggested_location_id": None,
                    "suggested_location_path": None,
                    "note": (
                        f"Previously registered '{obj.name}' was not detected in this scan "
                        "(may be occluded or moved). Not removed automatically — please confirm."
                    ),
                }
            )

        summary = {
            "added_count": sum(1 for item in items if item["change_type"] == "added"),
            "missing_count": sum(1 for item in items if item["change_type"] == "missing"),
            "moved_count": sum(1 for item in items if item["change_type"] == "possibly_moved"),
            "unchanged_count": sum(1 for item in items if item["change_type"] == "unchanged"),
        }

        return {
            "comparison_id": f"cmp-{uuid.uuid4().hex[:12]}",
            "location_id": location_id,
            "location_path": location_path,
            "model_name": model_name,
            "compared_at": datetime.now(timezone.utc).isoformat(),
            "summary": summary,
            "items": items,
        }

    def _pair_similarity(
        self,
        *,
        det: dict[str, Any],
        det_img_vec: list[float] | None,
        det_txt_vec: list[float] | None,
        obj: PriorObjectSnapshot,
    ) -> float:
        """Compute calibrated multi-signal similarity in [0.0, 1.0].

        Calibrates CLIP and Sentence-Transformer cosine baselines to avoid false
        positive matches between unrelated objects occupying the same shelf region.
        """
        raw_label = str(det.get("raw_label") or det.get("label") or "")
        category = str(det.get("category") or "Other")

        lex_sim = _lexical_label_similarity(raw_label, category, obj)
        raw_sem = _cosine_sim(det_txt_vec, obj.text_vector)
        cal_sem = max(0.0, min(1.0, (raw_sem - 0.35) / 0.65)) if raw_sem is not None else None
        label_sim = max(lex_sim, cal_sem) if cal_sem is not None else lex_sim

        raw_vis = _cosine_sim(det_img_vec, obj.image_vector)
        cal_vis = max(0.0, min(1.0, (raw_vis - 0.55) / 0.40)) if raw_vis is not None else None
        spat_sim = _spatial_similarity(det.get("bbox"), obj.bbox)

        # Gate: unrelated label + weak calibrated visual similarity must never match on location alone
        if label_sim < 0.25 and (cal_vis is None or cal_vis < 0.55):
            return round(min(0.25, label_sim), 4)

        signals: list[tuple[float, float]] = [(label_sim, 0.45)]
        if cal_vis is not None:
            signals.append((cal_vis, 0.40))
        if spat_sim is not None:
            signals.append((spat_sim, 0.15))

        total_weight = sum(w for _, w in signals)
        if total_weight <= 0.0:
            return 0.0
        weighted = sum(val * w for val, w in signals) / total_weight
        return round(max(0.0, min(1.0, weighted)), 4)

    def _find_cross_location_match(
        self,
        *,
        det: dict[str, Any],
        det_img_vec: list[float] | None,
        household_id: str | None,
        exclude_ids: set[str],
        other_household_objects: dict[str, PriorObjectSnapshot] | None,
    ) -> tuple[PriorObjectSnapshot, float] | None:
        if not other_household_objects:
            return None

        # Prefer CLIP + FAISS visual retrieval across other household locations
        if (
            self.vector_store is not None
            and det_img_vec is not None
            and household_id is not None
            and self.vector_store.image_index.total_vectors > 0
        ):
            hits = self.vector_store.image_index.search(
                household_id=household_id,
                query_vector=det_img_vec,
                top_k=3,
                min_score=self.cross_location_threshold,
                exclude_object_ids=exclude_ids,
            )
            for obj_id, vis_score in hits:
                cand = other_household_objects.get(obj_id)
                if cand is None:
                    continue
                lex = _lexical_label_similarity(
                    str(det.get("raw_label") or det.get("label") or ""),
                    str(det.get("category") or "Other"),
                    cand,
                )
                combined = 0.70 * vis_score + 0.30 * lex
                if combined >= self.cross_location_threshold:
                    return cand, combined

        return None

    def compare_two_images(
        self,
        *,
        before_image: bytes | Image.Image | str | Path,
        after_image: bytes | Image.Image | str | Path,
        location_id: str = "standalone",
        location_path: str = "Storage Area",
        conf_threshold: float | None = None,
    ) -> dict[str, Any]:
        """Standalone image-to-image comparison (before photo vs after photo) without a DB."""
        if self.detector is None:
            raise RuntimeError("YOLOObjectDetector is required for image comparison.")

        before_pil = (
            load_pil_image(Path(before_image).read_bytes())
            if isinstance(before_image, (str, Path))
            else load_pil_image(before_image)
        )
        before_det = self.detector.detect(before_pil, conf_threshold=conf_threshold)
        before_detections = before_det["detections"]

        before_vecs: list[list[float] | None] = [None] * len(before_detections)
        if self.clip_embedder is not None and before_detections:
            before_crops = [
                extract_crop_bytes(before_pil, d["bbox"], padding_ratio=0.04)
                for d in before_detections
            ]
            before_vecs = self.clip_embedder.embed_images_batch(before_crops)

        priors = [
            PriorObjectSnapshot(
                object_id=d["detection_id"],
                name=d["label"],
                category=d.get("category", "Other"),
                tags=[d.get("raw_label", "")],
                location_id=location_id,
                location_path=location_path,
                bbox=d["bbox"],
                image_vector=before_vecs[idx],
            )
            for idx, d in enumerate(before_detections)
        ]

        return self.compare_image_against_objects(
            new_image=after_image,
            location_id=location_id,
            location_path=location_path,
            prior_objects=priors,
            conf_threshold=conf_threshold,
        )
