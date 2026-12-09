from datetime import date

import pytest

from bot.schedule import next_due, parse_every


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

# TODO(codex): every:<n>d across month ends, leap day 2028-02-29.
