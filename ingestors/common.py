from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import hashlib

def parse_timestamp(value: str, default_timezone: str = "Asia/Kolkata") -> str:
    """Return ISO-8601 UTC timestamp; preserve original separately in event."""
    value = value.strip()
    formats = (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%d-%m-%Y %H:%M:%S",
        "%d-%m-%Y %H:%M",
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y %H:%M",
    )
    parsed = None
    for fmt in formats:
        try:
            parsed = datetime.strptime(value, fmt)
            break
        except ValueError:
            continue
    if parsed is None:
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(f"Unsupported timestamp: {value}") from exc

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=ZoneInfo(default_timezone))
    return parsed.astimezone(timezone.utc).isoformat()

def make_event_id(filename: str, row_number: int, source_type: str) -> str:
    raw = f"{filename}|{row_number}|{source_type}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:20].upper()
