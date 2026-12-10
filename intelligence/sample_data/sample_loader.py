"""Clean sample data loader kept strictly outside business logic (Rule #3)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.schemas import (
    InventoryItemSnapshot,
    LocationObservationRecord,
    SearchEventRecord,
)
from app.services.intelligence_hub import IntelligenceHub
from app.utils.time_utils import parse_timestamp
from app.voice.providers import MockSTTProvider

SAMPLE_DIR = Path(__file__).resolve().parent


def load_json(filename: str) -> dict[str, Any]:
    path = SAMPLE_DIR / filename
    return json.loads(path.read_text(encoding="utf-8"))


def build_sample_hub() -> tuple[IntelligenceHub, dict[str, Any]]:
    """Construct an IntelligenceHub populated from `sample_data/*.json`."""
    inv_data = load_json("mock_inventory.json")
    voice_data = load_json("mock_voice_queries.json")

    objects = [InventoryItemSnapshot(**obj) for obj in inv_data["objects"]]
    observations = [LocationObservationRecord(**obs) for obs in inv_data["observations"]]
    search_events = [SearchEventRecord(**ev) for ev in inv_data["search_events"]]
    loc_scans = {
        loc["id"]: parse_timestamp(loc["last_scanned_at"])
        for loc in inv_data["locations"]
        if loc.get("last_scanned_at")
    }

    transcript_map = {
        q["filename"]: q["transcript"] for q in voice_data["queries"]
    }
    mock_stt = MockSTTProvider(transcript_map=transcript_map)

    hub = IntelligenceHub(
        stt_provider=mock_stt,
        inventory=objects,
        observations=observations,
        search_events=search_events,
        location_last_scanned_at={k: v for k, v in loc_scans.items() if v is not None},
    )
    return hub, inv_data
