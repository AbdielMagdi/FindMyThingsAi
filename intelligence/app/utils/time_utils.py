"""Timezone-safe timestamp utilities."""
from __future__ import annotations

from datetime import datetime, timezone


def ensure_utc(dt: datetime) -> datetime:
    """Convert a naive or aware datetime to UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def parse_timestamp(value: datetime | str | None) -> datetime | None:
    """Parse ISO-8601 strings or datetimes into UTC-aware datetime objects."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return ensure_utc(value)
    cleaned = value.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    return ensure_utc(datetime.fromisoformat(cleaned))


def format_iso_utc(dt: datetime) -> str:
    """Format a datetime as an ISO-8601 UTC string ending with 'Z'."""
    return ensure_utc(dt).isoformat().replace("+00:00", "Z")


def days_between(earlier: datetime, later: datetime) -> float:
    """Return non-negative elapsed days (fractional) between two timestamps."""
    delta = ensure_utc(later) - ensure_utc(earlier)
    return max(0.0, delta.total_seconds() / 86400.0)
