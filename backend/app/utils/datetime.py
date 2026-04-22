from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo


SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")


def _parse_datetime(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            return datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return None
    return None


def to_timezone_naive(
    value: Any,
    *,
    assume_tz=UTC,
    target_tz=SHANGHAI_TZ,
) -> datetime | None:
    parsed = _parse_datetime(value)
    if parsed is None:
        return None
    if parsed.tzinfo is None:
        if assume_tz is None:
            return parsed
        parsed = parsed.replace(tzinfo=assume_tz)
    return parsed.astimezone(target_tz).replace(tzinfo=None)


def serialize_system_datetime(value: Any) -> str | None:
    normalized = to_timezone_naive(value, assume_tz=UTC, target_tz=SHANGHAI_TZ)
    return normalized.isoformat(timespec="seconds") if normalized else None


def serialize_source_datetime(value: Any) -> str | None:
    parsed = _parse_datetime(value)
    if parsed is None:
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(SHANGHAI_TZ).replace(tzinfo=None)
    return parsed.isoformat(timespec="seconds")
