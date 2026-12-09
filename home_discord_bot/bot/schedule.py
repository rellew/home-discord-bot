"""Pure functions for chore recurrence. No I/O: keep these fully unit-tested."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Recurrence:
    kind: str            # "daily" | "weekly" | "every" | "once"
    weekday: int | None = None   # 0=Mon, for weekly
    days: int | None = None      # for every:<n>d
    on: date | None = None       # for once


def parse_every(text: str) -> Recurrence:
    """Parse 'daily', 'weekly:mon', 'every:3d', 'once:2026-12-24'. Raise ValueError with a friendly message."""
    raise NotImplementedError  # TODO(codex)


def next_due(rule: Recurrence, after: date) -> date | None:
    """Next due date strictly after `after`. None for a completed 'once' chore."""
    raise NotImplementedError  # TODO(codex)
