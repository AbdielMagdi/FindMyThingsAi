"""Shared pytest fixtures for Member 4 tests."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import sys

import pytest

# Ensure `intelligence/` root is importable regardless of working directory
INTELLIGENCE_ROOT = Path(__file__).resolve().parents[1]
if str(INTELLIGENCE_ROOT) not in sys.path:
    sys.path.insert(0, str(INTELLIGENCE_ROOT))

from app.services.integration_adapters import MockSemanticSearchEngine  # noqa: E402
from sample_data.sample_loader import build_sample_hub, load_json  # noqa: E402


@pytest.fixture
def ref_now() -> datetime:
    return datetime(2026, 12, 10, 10, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def sample_hub():
    hub, meta = build_sample_hub()
    return hub, meta


@pytest.fixture
def sample_comparison_payload():
    return load_json("mock_comparison_scan.json")


@pytest.fixture
def sample_voice_payload():
    return load_json("mock_voice_queries.json")


@pytest.fixture
def sample_search_engine(sample_hub, ref_now):
    hub, _meta = sample_hub
    return MockSemanticSearchEngine(
        inventory_provider=lambda: hub.inventory,
        freshness_provider=lambda oid: hub.get_freshness(oid, now=ref_now),
    )
