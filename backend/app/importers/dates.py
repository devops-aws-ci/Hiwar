"""Lenient date parsing for imported history (always returns naive UTC)."""
import re
from datetime import datetime, timezone

from app.core.time import to_naive_utc

# 9+ digits: epoch seconds (or ms), optionally with a fractional part (Slack ts).
_EPOCH_RE = re.compile(r"^\d{9,}(\.\d+)?$")

_FR_FORMATS = (
    "%d/%m/%Y %H:%M:%S",
    "%d/%m/%Y %H:%M",
    "%d/%m/%Y",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d",
)


def parse_datetime(value: object) -> datetime:
    """Parse ISO 8601, French "JJ/MM/AAAA HH:MM", epoch seconds or Slack `ts`.

    Naive values are assumed to be UTC. Raises ValueError when unparseable.
    """
    if value is None or value == "":
        raise ValueError("date manquante")
    if isinstance(value, datetime):
        return to_naive_utc(value)
    if isinstance(value, (int, float)):
        return _from_epoch(float(value))
    text = str(value).strip()
    # Epoch seconds / Slack ts ("1612345678.000200").
    if _EPOCH_RE.match(text):
        return _from_epoch(float(text))
    iso = text.replace("Z", "+00:00") if text.endswith("Z") else text
    try:
        return to_naive_utc(datetime.fromisoformat(iso))
    except ValueError:
        pass
    for fmt in _FR_FORMATS:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    raise ValueError(f"date illisible : {text!r}")


def parse_optional(value: object) -> datetime | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    return parse_datetime(value)


def _from_epoch(seconds: float) -> datetime:
    # Milliseconds are common in exports from JS tools.
    if seconds > 1e11:
        seconds /= 1000.0
    return datetime.fromtimestamp(seconds, tz=timezone.utc).replace(tzinfo=None)
