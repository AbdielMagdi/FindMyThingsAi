"""Task 3: Visual Inventory Change Detection & Human-Confirmed Reconciliation.

Compares previously registered inventory at a storage location against newly
detected objects (from Member 3's YOLO/CLIP pipeline or mock JSON inputs).

Core Safety Guarantees:
1. NEVER automatically deletes missing objects or changes locations on scan.
2. Produces a transparent ComparisonReport distinguishing:
   - unchanged (re-detected at same location)
   - added (newly detected, not previously registered at this location)
   - missing (previously registered here, not detected in latest scan)
   - possibly_moved (detected here, closely matches an object registered elsewhere)
3. Applies changes ONLY through `reconcile()` with explicit user decisions,
   appending immutable observations to LocationHistoryService.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import math
import uuid

from ..history.service import LocationHistoryService
from ..schemas import (
    BoundingBox,
    ComparisonChangeItem,
    ComparisonReport,
    ComparisonSummary,
    ConfirmationStatus,
    DetectedItemInput,
    InventoryItemSnapshot,
    LocationObservationRecord,
    ObservationType,
    ReconciliationRequest,
    ReconciliationResult,
)
from ..utils.text_utils import cosine_similarity, label_similarity
from ..utils.time_utils import ensure_utc

try:
    import numpy as np
    from scipy.optimize import linear_sum_assignment

    _HAS_SCIPY = True
except Exception:  # pragma: no cover - fallback used only if scipy absent
    _HAS_SCIPY = False


@dataclass(frozen=True)
class ComparisonConfig:
    """Configurable thresholds for matching detections against prior inventory."""

    same_location_match_threshold: float = 0.50
    cross_location_move_threshold: float = 0.65
    min_detection_confidence: float = 0.25
    label_weight: float = 0.55
    embedding_weight: float = 0.30
    spatial_weight: float = 0.15


def _bbox_spatial_similarity(
    box_a: BoundingBox | None,
    box_b: BoundingBox | None,
) -> float | None:
    """Compute IoU + center proximity in [0.0, 1.0] when both bounding boxes exist."""
    if box_a is None or box_b is None:
        return None
    ax1, ay1 = box_a.x, box_a.y
    ax2, ay2 = box_a.x + box_a.width, box_a.y + box_a.height
    bx1, by1 = box_b.x, box_b.y
    bx2, by2 = box_b.x + box_b.width, box_b.y + box_b.height

    inter_w = max(0.0, min(ax2, bx2) - max(ax1, bx1))
    inter_h = max(0.0, min(ay2, by2) - max(ay1, by1))
    inter = inter_w * inter_h
    area_a = max(0.0, box_a.width * box_a.height)
    area_b = max(0.0, box_b.width * box_b.height)
    union = area_a + area_b - inter
    iou = inter / union if union > 0.0 else 0.0

    acx, acy = box_a.x + box_a.width / 2.0, box_a.y + box_a.height / 2.0
    bcx, bcy = box_b.x + box_b.width / 2.0, box_b.y + box_b.height / 2.0
    dist = math.hypot(acx - bcx, acy - bcy)
    center_prox = max(0.0, 1.0 - dist / 0.85)
    return round(0.65 * iou + 0.35 * center_prox, 4)


def _optimal_match(sim_matrix: list[list[float]]) -> list[tuple[int, int, float]]:
    """Find optimal 1-to-1 assignment maximizing total similarity."""
    if not sim_matrix or not sim_matrix[0]:
        return []

    if _HAS_SCIPY:
        arr = np.asarray(sim_matrix, dtype=np.float32)
        rows, cols = linear_sum_assignment(1.0 - arr)
        return [(int(r), int(c), float(arr[r, c])) for r, c in zip(rows, cols)]

    # Deterministic greedy fallback if scipy is unavailable
    candidates: list[tuple[float, int, int]] = []
    for r, row in enumerate(sim_matrix):
        for c, val in enumerate(row):
            candidates.append((val, r, c))
    candidates.sort(key=lambda t: t[0], reverse=True)
    used_r: set[int] = set()
    used_c: set[int] = set()
    pairs: list[tuple[int, int, float]] = []
    for val, r, c in candidates:
        if r not in used_r and c not in used_c:
            used_r.add(r)
            used_c.add(c)
            pairs.append((r, c, val))
    return pairs


class InventoryComparisonEngine:
    """Detects additions, missing items, and possible cross-location moves safely."""

    def __init__(self, config: ComparisonConfig | None = None) -> None:
        self.config = config or ComparisonConfig()

    def _pair_similarity(
        self,
        det: DetectedItemInput,
        item: InventoryItemSnapshot,
        *,
        include_spatial: bool = True,
    ) -> float:
        lex = label_similarity(
            detected_label=det.label,
            candidate_name=item.name,
            candidate_tags=item.tags,
            detected_category=det.category,
            candidate_category=item.category,
        )
        emb = cosine_similarity(det.embedding, item.embedding)
        spat = _bbox_spatial_similarity(det.bbox, item.bbox) if include_spatial else None

        # Gate: unrelated label without strong visual embedding should not match by position alone
        if lex < 0.25 and (emb is None or emb < 0.75):
            return round(min(0.25, lex), 4)

        signals: list[tuple[float, float]] = [(lex, self.config.label_weight)]
        if emb is not None:
            signals.append((emb, self.config.embedding_weight))
        if spat is not None:
            signals.append((spat, self.config.spatial_weight))

        total_w = sum(w for _, w in signals)
        if total_w <= 0.0:
            return 0.0
        weighted = sum(v * w for v, w in signals) / total_w
        return round(max(0.0, min(1.0, weighted)), 4)

    def compare(
        self,
        *,
        household_id: str,
        location_id: str,
        location_path: str,
        previous_inventory: list[InventoryItemSnapshot],
        new_detections: list[DetectedItemInput],
        other_location_inventory: list[InventoryItemSnapshot] | None = None,
        previous_image_url: str | None = None,
        new_image_url: str | None = None,
        previous_scan_at: datetime | None = None,
        compared_at: datetime | None = None,
    ) -> ComparisonReport:
        """Compare previous location inventory against newly detected objects.

        Does NOT mutate `previous_inventory` or delete any objects.
        """
        active_priors = [
            obj
            for obj in previous_inventory
            if not obj.is_archived and obj.location_id == location_id
        ]
        valid_detections = [
            det
            for det in new_detections
            if det.confidence >= self.config.min_detection_confidence
        ]

        matched_det_indices: set[int] = set()
        matched_prior_indices: set[int] = set()
        items: list[ComparisonChangeItem] = []

        # 1. Match detections against objects previously recorded at this location
        if valid_detections and active_priors:
            sim_matrix = [
                [
                    self._pair_similarity(det, obj, include_spatial=True)
                    for obj in active_priors
                ]
                for det in valid_detections
            ]
            for det_idx, prior_idx, score in _optimal_match(sim_matrix):
                if score >= self.config.same_location_match_threshold:
                    matched_det_indices.add(det_idx)
                    matched_prior_indices.add(prior_idx)
                    det = valid_detections[det_idx]
                    obj = active_priors[prior_idx]
                    items.append(
                        ComparisonChangeItem(
                            temp_id=f"cmp-unchanged-{uuid.uuid4().hex[:8]}",
                            change_type="unchanged",
                            detected_label=det.label,
                            detected_category=det.category,
                            confidence=det.confidence,
                            match_score=round(score, 4),
                            bbox=det.bbox,
                            existing_object_id=obj.object_id,
                            existing_object_name=obj.name,
                            previous_location_id=obj.location_id,
                            previous_location_path=obj.location_path,
                            suggested_location_id=location_id,
                            suggested_location_path=location_path,
                            requires_user_confirmation=True,
                            recommended_actions=["keep_present", "ignore"],
                            note=(
                                f"Re-detected '{obj.name}' as '{det.label}' "
                                f"(match {score:.2f}). Confirm to refresh verification timestamp."
                            ),
                        )
                    )

        # 2. Check unmatched detections for cross-location moves vs new additions
        other_candidates = [
            obj
            for obj in (other_location_inventory or [])
            if not obj.is_archived
            and obj.household_id == household_id
            and obj.location_id != location_id
        ]
        claimed_other_ids: set[str] = set()

        for det_idx, det in enumerate(valid_detections):
            if det_idx in matched_det_indices:
                continue

            best_move_obj: InventoryItemSnapshot | None = None
            best_move_score = 0.0
            for candidate in other_candidates:
                if candidate.object_id in claimed_other_ids:
                    continue
                score = self._pair_similarity(det, candidate, include_spatial=False)
                if score >= self.config.cross_location_move_threshold and score > best_move_score:
                    best_move_score = score
                    best_move_obj = candidate

            if best_move_obj is not None:
                claimed_other_ids.add(best_move_obj.object_id)
                items.append(
                    ComparisonChangeItem(
                        temp_id=f"cmp-moved-{uuid.uuid4().hex[:8]}",
                        change_type="possibly_moved",
                        detected_label=det.label,
                        detected_category=det.category,
                        confidence=det.confidence,
                        match_score=round(best_move_score, 4),
                        bbox=det.bbox,
                        existing_object_id=best_move_obj.object_id,
                        existing_object_name=best_move_obj.name,
                        previous_location_id=best_move_obj.location_id,
                        previous_location_path=best_move_obj.location_path,
                        suggested_location_id=location_id,
                        suggested_location_path=location_path,
                        requires_user_confirmation=True,
                        recommended_actions=["confirm_moved", "confirm_add", "ignore"],
                        note=(
                            f"Detected '{det.label}' resembles '{best_move_obj.name}' "
                            f"(previously recorded at '{best_move_obj.location_path}', "
                            f"match {best_move_score:.2f}). Confirm before updating location."
                        ),
                    )
                )
            else:
                items.append(
                    ComparisonChangeItem(
                        temp_id=f"cmp-added-{uuid.uuid4().hex[:8]}",
                        change_type="added",
                        detected_label=det.label,
                        detected_category=det.category,
                        confidence=det.confidence,
                        match_score=None,
                        bbox=det.bbox,
                        existing_object_id=None,
                        existing_object_name=None,
                        previous_location_id=None,
                        previous_location_path=None,
                        suggested_location_id=location_id,
                        suggested_location_path=location_path,
                        requires_user_confirmation=True,
                        recommended_actions=["confirm_add", "ignore"],
                        note=(
                            f"Possible new item '{det.label}' detected at '{location_path}'. "
                            "Not added automatically — confirm to register."
                        ),
                    )
                )

        # 3. Unmatched prior objects -> missing (NEVER auto-deleted!)
        for prior_idx, obj in enumerate(active_priors):
            if prior_idx in matched_prior_indices:
                continue
            items.append(
                ComparisonChangeItem(
                    temp_id=f"cmp-missing-{uuid.uuid4().hex[:8]}",
                    change_type="missing",
                    detected_label=None,
                    detected_category=None,
                    confidence=None,
                    match_score=0.0,
                    bbox=obj.bbox,
                    existing_object_id=obj.object_id,
                    existing_object_name=obj.name,
                    previous_location_id=obj.location_id,
                    previous_location_path=obj.location_path,
                    suggested_location_id=None,
                    suggested_location_path=None,
                    requires_user_confirmation=True,
                    recommended_actions=[
                        "mark_possibly_moved",
                        "confirm_moved",
                        "keep_present",
                        "archive",
                        "ignore",
                    ],
                    note=(
                        f"Previously recorded '{obj.name}' was not detected in this scan "
                        "(may be occluded or moved). Not deleted automatically — confirm action."
                    ),
                )
            )

        summary = ComparisonSummary(
            added_count=sum(1 for i in items if i.change_type == "added"),
            missing_count=sum(1 for i in items if i.change_type == "missing"),
            moved_count=sum(1 for i in items if i.change_type == "possibly_moved"),
            unchanged_count=sum(1 for i in items if i.change_type == "unchanged"),
        )

        return ComparisonReport(
            comparison_id=f"cmp-{uuid.uuid4().hex[:12]}",
            household_id=household_id,
            location_id=location_id,
            location_path=location_path,
            previous_image_url=previous_image_url,
            new_image_url=new_image_url,
            previous_scan_at=ensure_utc(previous_scan_at) if previous_scan_at else None,
            compared_at=ensure_utc(compared_at or datetime.now(timezone.utc)),
            auto_applied=False,
            summary=summary,
            items=items,
        )

    def reconcile(
        self,
        *,
        request: ReconciliationRequest,
        inventory: dict[str, InventoryItemSnapshot],
        history_service: LocationHistoryService,
        now: datetime | None = None,
    ) -> ReconciliationResult:
        """Apply ONLY user-confirmed changes to inventory and append immutable history."""
        ts = ensure_utc(now or datetime.now(timezone.utc))
        added_count = 0
        updated_count = 0
        moved_count = 0
        archived_count = 0
        ignored_count = 0
        created_ids: list[str] = []
        created_observations: list[LocationObservationRecord] = []

        for decision in request.decisions:
            if decision.action == "ignore":
                ignored_count += 1
                continue

            if decision.action == "confirm_add":
                if not decision.object_name or not decision.object_name.strip():
                    raise ValueError("confirm_add decision requires a non-empty object_name.")
                new_id = decision.object_id or f"obj-{uuid.uuid4().hex[:10]}"
                new_item = InventoryItemSnapshot(
                    object_id=new_id,
                    household_id=request.household_id,
                    name=decision.object_name.strip(),
                    category=(decision.category or "Other").strip(),
                    location_id=request.location_id,
                    location_path=request.location_path,
                    last_verified_at=ts,
                )
                inventory[new_id] = new_item
                obs = history_service.record_observation(
                    object_id=new_id,
                    object_name=new_item.name,
                    household_id=request.household_id,
                    location_id=request.location_id,
                    location_path=request.location_path,
                    observation_type=ObservationType.REGISTERED,
                    confirmation_status=ConfirmationStatus.CONFIRMED,
                    observed_by_user_id=request.confirmed_by_user_id,
                    observed_by_name=request.confirmed_by_name,
                    note=decision.note
                    or f"Confirmed new object from comparison {request.comparison_id}.",
                    observed_at=ts,
                )
                created_ids.append(new_id)
                created_observations.append(obs)
                added_count += 1
                continue

            if not decision.object_id or decision.object_id not in inventory:
                raise ValueError(
                    f"Action '{decision.action}' requires an existing object_id in inventory."
                )

            target = inventory[decision.object_id]

            if decision.action == "keep_present":
                inventory[target.object_id] = target.model_copy(
                    update={"last_verified_at": ts}
                )
                obs = history_service.record_observation(
                    object_id=target.object_id,
                    object_name=target.name,
                    household_id=request.household_id,
                    location_id=target.location_id,
                    location_path=target.location_path,
                    observation_type=ObservationType.REDETECTED,
                    confirmation_status=ConfirmationStatus.CONFIRMED,
                    observed_by_user_id=request.confirmed_by_user_id,
                    observed_by_name=request.confirmed_by_name,
                    note=decision.note
                    or f"Confirmed still present during comparison {request.comparison_id}.",
                    observed_at=ts,
                )
                created_observations.append(obs)
                updated_count += 1

            elif decision.action == "mark_possibly_moved":
                # Keep object in inventory without deleting it; log unconfirmed missing observation
                obs = history_service.record_observation(
                    object_id=target.object_id,
                    object_name=target.name,
                    household_id=request.household_id,
                    location_id=target.location_id,
                    location_path=target.location_path,
                    observation_type=ObservationType.MISSING_IN_SCAN,
                    confirmation_status=ConfirmationStatus.UNCONFIRMED,
                    observed_by_user_id=request.confirmed_by_user_id,
                    observed_by_name=request.confirmed_by_name,
                    note=decision.note
                    or f"Not detected in comparison {request.comparison_id}; flagged as possibly moved.",
                    observed_at=ts,
                )
                created_observations.append(obs)
                updated_count += 1

            elif decision.action == "confirm_moved":
                dest_id = decision.new_location_id or request.location_id
                dest_path = decision.new_location_path or request.location_path
                inventory[target.object_id] = target.model_copy(
                    update={
                        "location_id": dest_id,
                        "location_path": dest_path,
                        "last_verified_at": ts,
                    }
                )
                obs = history_service.record_move(
                    object_id=target.object_id,
                    object_name=target.name,
                    household_id=request.household_id,
                    new_location_id=dest_id,
                    new_location_path=dest_path,
                    confirmed=True,
                    observed_by_user_id=request.confirmed_by_user_id,
                    observed_by_name=request.confirmed_by_name,
                    note=decision.note
                    or f"Confirmed moved from '{target.location_path}' to '{dest_path}' ({request.comparison_id}).",
                    observed_at=ts,
                )
                created_observations.append(obs)
                moved_count += 1
                updated_count += 1

            elif decision.action == "archive":
                inventory[target.object_id] = target.model_copy(
                    update={"is_archived": True}
                )
                obs = history_service.record_observation(
                    object_id=target.object_id,
                    object_name=target.name,
                    household_id=request.household_id,
                    location_id=target.location_id,
                    location_path=target.location_path,
                    observation_type=ObservationType.MANUAL_UPDATE,
                    confirmation_status=ConfirmationStatus.CONFIRMED,
                    observed_by_user_id=request.confirmed_by_user_id,
                    observed_by_name=request.confirmed_by_name,
                    note=decision.note
                    or f"Explicitly archived by user during comparison {request.comparison_id}.",
                    observed_at=ts,
                )
                created_observations.append(obs)
                archived_count += 1
                updated_count += 1

        return ReconciliationResult(
            comparison_id=request.comparison_id,
            added_count=added_count,
            updated_count=updated_count,
            moved_count=moved_count,
            archived_count=archived_count,
            ignored_count=ignored_count,
            history_entries_created=len(created_observations),
            created_object_ids=created_ids,
            observations_created=created_observations,
            message=(
                f"Reconciled comparison {request.comparison_id}: "
                f"{added_count} added, {moved_count} moved, {updated_count} updated, "
                f"{archived_count} archived, {ignored_count} ignored."
            ),
        )
