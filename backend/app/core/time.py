"""Datetime helpers.

SQLite has no timezone-aware type: SQLAlchemy stores naive values. The whole
app therefore stores **naive UTC** datetimes and normalizes every incoming
value (API payloads, imported history) through `to_naive_utc`, so that
chronological comparisons — the backbone of message ordering and unread
counts — never mix aware and naive values.
"""
from datetime import datetime, timezone


def utcnow() -> datetime:
    """Current UTC time as a naive datetime (storage convention)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def to_naive_utc(value: datetime) -> datetime:
    """Convert any datetime to naive UTC (aware values are shifted first)."""
    if value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    return value
