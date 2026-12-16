from datetime import UTC, datetime, timedelta

from app.services.local_day import local_day


def test_day_is_local_midnight_to_midnight_in_utc() -> None:
    # 01:00 on 17 Dec in India is still 16 Dec in UTC.
    day = local_day("Asia/Kolkata", datetime(2026, 12, 16, 19, 30, tzinfo=UTC))
    assert day.start == datetime(2026, 12, 16, 18, 30, tzinfo=UTC)
    assert day.end == datetime(2026, 12, 17, 18, 30, tzinfo=UTC)


def test_midnight_starts_the_new_day() -> None:
    day = local_day("Asia/Kolkata", datetime(2026, 12, 16, 18, 30, tzinfo=UTC))
    assert day.start == datetime(2026, 12, 16, 18, 30, tzinfo=UTC)


def test_spring_forward_day_is_23_hours() -> None:
    day = local_day("America/New_York", datetime(2026, 3, 8, 15, 0, tzinfo=UTC))
    assert day.start == datetime(2026, 3, 8, 5, 0, tzinfo=UTC)  # EST midnight
    assert day.end - day.start == timedelta(hours=23)


def test_fall_back_day_is_25_hours() -> None:
    day = local_day("America/New_York", datetime(2026, 11, 1, 15, 0, tzinfo=UTC))
    assert day.start == datetime(2026, 11, 1, 4, 0, tzinfo=UTC)  # EDT midnight
    assert day.end - day.start == timedelta(hours=25)


def test_midnight_skipped_by_dst_starts_the_day_after_the_gap() -> None:
    # Chile jumps from 00:00 to 01:00 on 6 Sep 2026; the day starts at 01:00 local (04:00 UTC).
    day = local_day("America/Santiago", datetime(2026, 9, 6, 12, 0, tzinfo=UTC))
    assert day.start == datetime(2026, 9, 6, 4, 0, tzinfo=UTC)
    assert day.end - day.start == timedelta(hours=23)


def test_unknown_timezone_falls_back_to_utc() -> None:
    day = local_day("Not/AZone", datetime(2026, 12, 16, 10, 0, tzinfo=UTC))
    assert day.start == datetime(2026, 12, 16, tzinfo=UTC)
    assert day.end == datetime(2026, 12, 17, tzinfo=UTC)
