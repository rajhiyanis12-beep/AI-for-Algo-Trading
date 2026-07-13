"""Date and day-count helpers (ACT/365 fixed, documented in docs/schemas.md)."""
from __future__ import annotations
from datetime import date, datetime, timezone

DAY_COUNT_BASIS = 365.0  # ACT/365 fixed


def year_fraction(start: date, end: date) -> float:
    """Year fraction between two dates under ACT/365 fixed."""
    return max((end - start).days, 0) / DAY_COUNT_BASIS


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
