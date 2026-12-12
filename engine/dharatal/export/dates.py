"""Dates in exported documents: the Indian calendar day, written out."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))


def review_day(iso: str | None) -> str:
    """``2026-12-12T23:34:31Z`` -> ``13 Dec 2026`` (the day in India, not in UTC)."""
    if not iso:
        return "-"
    try:
        when = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return iso[:10]
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when.astimezone(IST).strftime("%-d %b %Y")
