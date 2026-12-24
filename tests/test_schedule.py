from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from bot.schedule import first_due, next_due, parse_every, suggest_every


@pytest.mark.parametrize("text", ["daily", "weekly:mon", "every:3d", "once:2026-12-24"])
def test_parse_valid(text):
    parse_every(text)


@pytest.mark.parametrize("text", ["", "weekly:funday", "every:0d", "once:2026-13-01", "hourly"])
def test_parse_invalid(text):
    with pytest.raises(ValueError):
        parse_every(text)


@pytest.mark.parametrize(
    ("today", "expected"),
    [
        (date(2026, 12, 9), date(2026, 12, 17)),  # Wednesday, early
        (date(2026, 12, 10), date(2026, 12, 17)),  # Thursday, on time
        (date(2026, 12, 13), date(2026, 12, 17)),  # less than one interval late
        (date(2026, 12, 31), date(2027, 1, 7)),   # several intervals late, on a recurrence date
    ],
)
def test_weekly_completion_keeps_due_date_cadence(today, expected):
    due = date(2026, 12, 10)
    assert next_due(parse_every("weekly:thu"), due, today) == expected


@pytest.mark.parametrize("today", [date(2026, 12, 23), date(2026, 12, 24), date(2026, 12, 25)])
def test_once_done_returns_none(today):
    due = date(2026, 12, 24)
    assert next_due(parse_every("once:2026-12-24"), due, today) is None


def test_overdue_interval_keeps_its_cadence_across_month_end():
    due = date(2026, 1, 30)
    today = date(2026, 2, 3)
    assert next_due(parse_every("every:3d"), due, today) == date(2026, 2, 5)


@pytest.mark.parametrize(
    ("rule", "completed", "expected"),
    [
        ("every:3d", date(2026, 1, 30), date(2026, 2, 2)),
        ("every:2d", date(2028, 2, 27), date(2028, 2, 29)),
        ("daily", date(2028, 2, 29), date(2028, 3, 1)),
        ("weekly:mon", date(2026, 12, 28), date(2027, 1, 4)),
    ],
)
def test_next_due_across_month_ends(rule, completed, expected):
    assert next_due(parse_every(rule), completed, completed) == expected


@pytest.mark.parametrize(
    ("completed", "expected", "hours"),
    [
        (date(2026, 3, 7), date(2026, 3, 8), 23),
        (date(2026, 10, 31), date(2026, 11, 1), 25),
    ],
)
def test_daily_recurrence_uses_local_calendar_across_dst(completed, expected, hours):
    local_time = time(9, tzinfo=ZoneInfo("America/New_York"))
    next_day = next_due(parse_every("every:1d"), completed, completed)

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


@pytest.mark.parametrize(
    ("typed", "first"),
    [
        ("", ("Every day", "daily")),
        ("thu", ("Every Thursday", "weekly:thu")),
        ("5", ("Every 5 days", "every:5d")),
        ("every 5 days", ("Every 5 days", "every:5d")),
        ("tomorrow", ("Once, tomorrow", "once:2027-01-01")),
        ("2027-02-03", ("Once, on 2027-02-03", "once:2027-02-03")),
        ("weekly:mon", ("Every Monday", "weekly:mon")),
    ],
)
def test_suggestions_are_valid_rules(typed, first):
    choices = suggest_every(typed, date(2026, 12, 31))
    assert choices[0] == first
    for _, rule in choices:
        parse_every(rule)
