"""Task 4: Evidence-Based Related Object Recommendation Engine.

Generates related-object suggestions strictly from recorded household data:
1. Current co-location (objects currently stored in the same location).
2. Co-search patterns (objects searched in the same user session window).
3. Historical co-location (objects that previously shared confirmed locations).

Never fabricates arbitrary recommendations without supporting inventory evidence.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import timedelta

from ..schemas import (
    AssociationType,
    ConfirmationStatus,
    InventoryItemSnapshot,
    LocationObservationRecord,
    ObjectRecommendation,
    ObservationType,
    RecommendationEvidence,
    SearchEventRecord,
)
from ..utils.time_utils import ensure_utc


@dataclass(frozen=True)
class RecommendationConfig:
    """Configurable weights for evidence-based recommendation scoring."""

    co_search_window_minutes: int = 30
    current_co_location_weight: float = 0.40
    historical_co_location_weight: float = 0.25
    co_search_weight: float = 0.45
    min_strength_score: float = 0.05


def _compute_strength(
    current_co_loc: int,
    historical_co_loc: int,
    co_search: int,
    cfg: RecommendationConfig,
) -> float:
    weighted = (
        current_co_loc * cfg.current_co_location_weight
        + historical_co_loc * cfg.historical_co_location_weight
        + co_search * cfg.co_search_weight
    )
    if weighted <= 0.0:
        return 0.0
    # Smooth saturating curve in (0, 0.99]
    score = (weighted / (weighted + 1.0)) * 0.85 + 0.14
    return round(min(0.99, score), 4)


def _derive_association_type_and_reason(
    current_co_loc: int,
    historical_co_loc: int,
    co_search: int,
    shared_locations: list[str],
) -> tuple[AssociationType, str]:
    total_loc = current_co_loc + historical_co_loc
    loc_preview = shared_locations[0] if shared_locations else "a shared storage area"

    if total_loc > 0 and co_search > 0:
        assoc_type = AssociationType.BOTH
        parts = []
        if current_co_loc > 0:
            parts.append(f"currently stored together at {loc_preview}")
        elif historical_co_loc > 0:
            parts.append(
                f"historically stored together ({historical_co_loc} shared location(s))"
            )
        parts.append(f"searched together in {co_search} session(s)")
        reason = " and ".join(parts).capitalize() + "."
    elif co_search > 0:
        assoc_type = AssociationType.CO_SEARCHED
        reason = f"Frequently searched together in this household ({co_search} session(s))."
    elif current_co_loc > 0:
        assoc_type = AssociationType.CO_LOCATED
        if historical_co_loc > 0:
            reason = (
                f"Currently stored together at {loc_preview} and previously shared "
                f"{historical_co_loc} historical location(s)."
            )
        else:
            reason = f"Stored together at {loc_preview}."
    else:
        assoc_type = AssociationType.HISTORICALLY_CO_LOCATED
        reason = (
            f"Historically stored together across {historical_co_loc} location(s) "
            f"(e.g., {loc_preview})."
        )

    return assoc_type, reason


class RelatedObjectRecommendationEngine:
    """Computes household-isolated, evidence-backed object recommendations."""

    def __init__(self, config: RecommendationConfig | None = None) -> None:
        self.config = config or RecommendationConfig()

    def recommend_for_object(
        self,
        *,
        source_object_id: str,
        household_objects: list[InventoryItemSnapshot],
        observations: list[LocationObservationRecord] | None = None,
        search_events: list[SearchEventRecord] | None = None,
        top_k: int = 5,
    ) -> list[ObjectRecommendation]:
        """Return up to `top_k` evidence-backed recommendations for `source_object_id`."""
        obj_map = {
            obj.object_id: obj
            for obj in household_objects
            if not obj.is_archived
        }
        source = obj_map.get(source_object_id)
        if source is None:
            return []

        household_id = source.household_id
        # Enforce strict household isolation
        peers = {
            oid: obj
            for oid, obj in obj_map.items()
            if oid != source_object_id and obj.household_id == household_id
        }
        if not peers:
            return []

        current_co_loc: dict[str, int] = defaultdict(int)
        historical_co_loc: dict[str, int] = defaultdict(int)
        co_search: dict[str, int] = defaultdict(int)
        shared_locs: dict[str, list[str]] = defaultdict(list)

        # 1. Current co-location signal
        for pid, peer in peers.items():
            if peer.location_id == source.location_id:
                current_co_loc[pid] += 1
                if source.location_path not in shared_locs[pid]:
                    shared_locs[pid].append(source.location_path)

        # 2. Historical co-location signal from confirmed non-missing observations
        if observations:
            confirmed_obs = [
                obs
                for obs in observations
                if obs.household_id == household_id
                and obs.confirmation_status == ConfirmationStatus.CONFIRMED
                and obs.observation_type != ObservationType.MISSING_IN_SCAN
            ]
            source_locations: dict[str, str] = {}
            peer_locations: dict[str, dict[str, str]] = defaultdict(dict)

            for obs in confirmed_obs:
                if obs.object_id == source_object_id:
                    source_locations[obs.location_id] = obs.location_path
                elif obs.object_id in peers:
                    peer_locations[obs.object_id][obs.location_id] = obs.location_path

            for pid, loc_dict in peer_locations.items():
                overlap_ids = set(source_locations.keys()) & set(loc_dict.keys())
                # Count historical locations beyond or including prior confirmed visits
                for loc_id in sorted(overlap_ids):
                    # Avoid double-counting the exact current location unless it appeared in history
                    if (
                        loc_id == source.location_id
                        and peers[pid].location_id == source.location_id
                    ):
                        continue
                    historical_co_loc[pid] += 1
                    path = source_locations[loc_id]
                    if path not in shared_locs[pid]:
                        shared_locs[pid].append(path)

        # 3. Co-search signal within user session window
        if search_events:
            hh_events = [
                ev
                for ev in search_events
                if ev.household_id == household_id
            ]
            by_user: dict[str, list[SearchEventRecord]] = defaultdict(list)
            for ev in hh_events:
                by_user[ev.user_id].append(ev)

            window = timedelta(minutes=self.config.co_search_window_minutes)
            for user_events in by_user.values():
                user_events.sort(key=lambda e: ensure_utc(e.created_at))
                # Collect object IDs hit by each event
                event_hits: list[tuple[SearchEventRecord, set[str]]] = []
                for ev in user_events:
                    hits = set(ev.matched_object_ids)
                    if ev.top_object_id:
                        hits.add(ev.top_object_id)
                    event_hits.append((ev, hits))

                # Compare pairs of events within the session window
                for idx, (ev_a, hits_a) in enumerate(event_hits):
                    if source_object_id not in hits_a:
                        continue
                    t_a = ensure_utc(ev_a.created_at)
                    # Same-event co-occurrence (excluding source)
                    for other_id in hits_a:
                        if other_id in peers:
                            co_search[other_id] += 1
                    # Neighboring events within session window
                    for jdx, (ev_b, hits_b) in enumerate(event_hits):
                        if jdx == idx:
                            continue
                        t_b = ensure_utc(ev_b.created_at)
                        if abs(t_b - t_a) <= window:
                            for other_id in hits_b:
                                if other_id in peers:
                                    co_search[other_id] += 1

        # Build evidence-backed recommendations ONLY for peers with positive evidence
        recommendations: list[ObjectRecommendation] = []
        candidate_ids = (
            set(current_co_loc.keys())
            | set(historical_co_loc.keys())
            | set(co_search.keys())
        )
        for pid in candidate_ids:
            c_loc = current_co_loc[pid]
            h_loc = historical_co_loc[pid]
            c_src = co_search[pid]
            if c_loc == 0 and h_loc == 0 and c_src == 0:
                continue

            strength = _compute_strength(c_loc, h_loc, c_src, self.config)
            if strength < self.config.min_strength_score:
                continue

            assoc_type, reason = _derive_association_type_and_reason(
                c_loc, h_loc, c_src, shared_locs[pid]
            )
            peer = peers[pid]
            recommendations.append(
                ObjectRecommendation(
                    source_object_id=source.object_id,
                    source_object_name=source.name,
                    related_object_id=peer.object_id,
                    related_object_name=peer.name,
                    related_object_category=peer.category,
                    related_object_location_path=peer.location_path,
                    association_type=assoc_type,
                    strength_score=strength,
                    evidence=RecommendationEvidence(
                        current_co_location_count=c_loc,
                        historical_co_location_count=h_loc,
                        co_search_count=c_src,
                        shared_locations=shared_locs[pid],
                    ),
                    reason=reason,
                )
            )

        recommendations.sort(
            key=lambda r: (
                r.strength_score,
                r.evidence.co_search_count,
                r.evidence.current_co_location_count,
                r.evidence.historical_co_location_count,
            ),
            reverse=True,
        )
        return recommendations[: max(0, top_k)]

    def recommend_for_household(
        self,
        *,
        household_id: str,
        household_objects: list[InventoryItemSnapshot],
        observations: list[LocationObservationRecord] | None = None,
        search_events: list[SearchEventRecord] | None = None,
        top_k: int = 10,
    ) -> list[ObjectRecommendation]:
        """Return top distinct related-object pairs across a household."""
        active = [
            obj
            for obj in household_objects
            if not obj.is_archived and obj.household_id == household_id
        ]
        seen_pairs: set[tuple[str, str]] = set()
        all_recs: list[ObjectRecommendation] = []
        for obj in active:
            recs = self.recommend_for_object(
                source_object_id=obj.object_id,
                household_objects=active,
                observations=observations,
                search_events=search_events,
                top_k=top_k,
            )
            for rec in recs:
                pair_key = tuple(sorted((rec.source_object_id, rec.related_object_id)))
                if pair_key not in seen_pairs:
                    seen_pairs.add(pair_key)
                    all_recs.append(rec)

        all_recs.sort(key=lambda r: r.strength_score, reverse=True)
        return all_recs[: max(0, top_k)]
