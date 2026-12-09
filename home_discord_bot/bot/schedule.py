"""Pure calendar arithmetic for chore recurrence."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


@dataclass(frozen=True)
class Recurrence:
    kind: str
    weekday: int | None = None
    days: int | None = None
    on: date | None = None


def parse_every(text: str) -> Recurrence:
    text = text.strip().lower()
    if text == "daily":
        return Recurrence("daily")

    kind, _, value = text.partition(":")
    if kind == "weekly" and value in WEEKDAYS:
        return Recurrence(kind, weekday=WEEKDAYS.index(value))
    if kind == "every" and re.fullmatch(r"[0-9]{1,7}d", value):
        days = int(value[:-1])
        if 0 < days <= (date.max - date.min).days:
            return Recurrence(kind, days=days)
    if kind == "once" and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        try:
            return Recurrence(kind, on=date.fromisoformat(value))
        except ValueError:
            raise ValueError("Enter a valid calendar date for once:YYYY-MM-DD.") from None
    raise ValueError("Use daily, weekly:mon (any weekday), every:3d, or once:YYYY-MM-DD.")


def next_due(rule: Recurrence, after: date) -> date | None:
    """Return the next recurring date after completion, or None for a one-time chore."""
    if rule.kind == "once":
        return None
    if rule.kind == "weekly" and rule.weekday is not None:
        return after + timedelta(days=(rule.weekday - after.weekday()) % 7 or 7)
    return after + timedelta(days=rule.days or 1)


def first_due(rule: Recurrence, today: date) -> date:
    """Start interval chores today and weekly chores on their next matching weekday."""
    if rule.on is not None:
        return rule.on
    if rule.weekday is not None:
        return today + timedelta(days=(rule.weekday - today.weekday()) % 7)
    return today
