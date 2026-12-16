"""The calendar day a moment falls on in a user's timezone, as a UTC interval."""

from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


@dataclass(frozen=True)
class LocalDay:
    start: datetime  # local midnight, in UTC
    end: datetime  # the next local midnight, in UTC (exclusive)


def zone(timezone: str) -> ZoneInfo:
    """The IANA zone, or UTC if the name is unknown."""
    try:
        return ZoneInfo(timezone)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def _midnight(day, tz: ZoneInfo) -> datetime:
    # A midnight skipped by a DST jump resolves (fold=0) to the first instant after the gap,
    # and a repeated one to its first occurrence: either way, the day's first instant.
    return datetime.combine(day, time.min, tzinfo=tz).astimezone(UTC)


def local_day(timezone: str, now: datetime) -> LocalDay:
    """The day `now` (tz-aware) falls on in `timezone`, midnight to midnight.

    Built from calendar dates, not by adding 24 hours, so DST days are 23 or 25 hours long.
    """
    tz = zone(timezone)
    today = now.astimezone(tz).date()
    return LocalDay(start=_midnight(today, tz), end=_midnight(today + timedelta(days=1), tz))
