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


def suggest_every(text: str, today: date) -> list[tuple[str, str]]:
    """Readable (label, rule) choices for what someone has typed so far."""
    typed = text.strip().lower()
    choices = [("Every day", "daily")]
    choices += [(f"Every {day:%A}", f"weekly:{WEEKDAYS[day.weekday()]}") for day in (
        date(2024, 1, 1) + timedelta(days=offset) for offset in range(7)
    )]
    choices += [("Every 2 weeks", "every:14d"), ("Every 30 days", "every:30d")]
    choices += [
        ("Once, today", f"once:{today}"),
        ("Once, tomorrow", f"once:{today + timedelta(days=1)}"),
    ]
    matches = [choice for choice in choices if typed in choice[0].lower() or choice[1].startswith(typed)]
    if number := re.fullmatch(r"(?:every )?([1-9][0-9]{0,2})(?: ?d(?:ays?)?)?", typed):
        matches.insert(0, (f"Every {number[1]} days", f"every:{number[1]}d"))
    try:
        matches.insert(0, (f"Once, on {date.fromisoformat(typed)}", f"once:{date.fromisoformat(typed)}"))
    except ValueError:
        pass
    return matches


def next_due(rule: Recurrence, due: date, today: date) -> date | None:
    """Advance from due to the first later occurrence strictly after today."""
    if rule.kind == "once":
        return None
    step = 7 if rule.kind == "weekly" else rule.days or 1
    intervals = max(0, (today - due).days) // step + 1
    return due + timedelta(days=intervals * step)


def first_due(rule: Recurrence, today: date) -> date:
    """Start interval chores today and weekly chores on their next matching weekday."""
    if rule.on is not None:
        return rule.on
    if rule.weekday is not None:
        return today + timedelta(days=(rule.weekday - today.weekday()) % 7)
    return today
