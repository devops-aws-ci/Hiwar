"""Shared schema types."""
from datetime import datetime, timezone
from typing import Annotated

from pydantic import PlainSerializer


def _serialize_utc(value: datetime) -> str:
    """Naive UTC (storage convention) → ISO 8601 with an explicit 'Z'.

    Without the suffix, browsers would parse the value as local time and
    shift every message timestamp by the user's UTC offset.
    """
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


UtcDatetime = Annotated[datetime, PlainSerializer(_serialize_utc, return_type=str)]
