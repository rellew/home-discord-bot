from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from bot.schedule import first_due, next_due, parse_every


@pytest.mark.parametrize("text", ["daily", "weekly:mon", "every:3d", "once:2026-12-24"])
def test_parse_valid(text):
    parse_every(text)


@pytest.mark.parametrize("text", ["", "weekly:funday", "every:0d", "once:2026-13-01", "hourly"])
def test_parse_invalid(text):
    with pytest.raises(ValueError):
        parse_every(text)


def test_daily_next():
    assert next_due(parse_every("daily"), date(2026, 12, 31)) == date(2027, 1, 1)


def test_weekly_next_same_weekday_goes_a_week_ahead():
    # 2026-12-07 is a Monday
    assert next_due(parse_every("weekly:mon"), date(2026, 12, 7)) == date(2026, 12, 14)


def test_once_done_returns_none():
    assert next_due(parse_every("once:2026-12-24"), date(2026, 12, 24)) is None



@pytest.mark.parametrize(
    ("rule", "completed", "expected"),
    [
        ("every:3d", date(2026, 1, 30), date(2026, 2, 2)),
        ("every:2d", date(2028, 2, 27), date(2028, 2, 29)),
        ("daily", date(2028, 2, 29), date(2028, 3, 1)),
        ("weekly:mon", date(2026, 12, 31), date(2027, 1, 4)),
    ],
)
def test_next_due_across_month_ends(rule, completed, expected):
    assert next_due(parse_every(rule), completed) == expected


@pytest.mark.parametrize(
    ("completed", "expected", "hours"),
    [
        (date(2026, 3, 7), date(2026, 3, 8), 23),
        (date(2026, 10, 31), date(2026, 11, 1), 25),
    ],
)
def test_daily_recurrence_uses_local_calendar_across_dst(completed, expected, hours):
    local_time = time(9, tzinfo=ZoneInfo("America/New_York"))
    next_day = next_due(parse_every("every:1d"), completed)

    assert next_day == expected
    before = datetime.combine(completed, local_time).astimezone(UTC)
    after = datetime.combine(next_day, local_time).astimezone(UTC)
    assert after - before == timedelta(hours=hours)


@pytest.mark.parametrize(
    ("rule", "expected"),
    [
        ("weekly:mon", date(2026, 12, 7)),
        ("weekly:sun", date(2026, 12, 13)),
        ("once:2026-12-24", date(2026, 12, 24)),
        ("every:3d", date(2026, 12, 7)),
    ],
)
def test_first_due(rule, expected):
    assert first_due(parse_every(rule), date(2026, 12, 7)) == expected
