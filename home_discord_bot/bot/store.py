"""SQLite persistence for chores. Use the stdlib sqlite3 via asyncio.to_thread."""
from __future__ import annotations

SCHEMA = """
CREATE TABLE IF NOT EXISTS chores (
    id          INTEGER PRIMARY KEY,
    title       TEXT NOT NULL,
    assignee    TEXT NOT NULL,          -- person name or 'both'
    every       TEXT NOT NULL,          -- raw rule, parsed by schedule.parse_every
    next_due    TEXT,                   -- ISO date, NULL when a 'once' chore is done
    last_nudged TEXT,                   -- ISO date of last overdue nudge
    created_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS completions (
    id        INTEGER PRIMARY KEY,
    chore_id  INTEGER NOT NULL REFERENCES chores(id) ON DELETE CASCADE,
    done_by   INTEGER NOT NULL,         -- discord user id
    done_at   TEXT NOT NULL             -- ISO datetime, UTC
);
"""


class ChoreStore:
    def __init__(self, path: str) -> None:
        self.path = path

    async def init(self) -> None: ...          # TODO(codex): create tables, PRAGMA foreign_keys=ON
    async def add(self, title: str, assignee: str, every: str, first_due: str) -> int: ...
    async def list_due(self, on_or_before: str, assignee: str | None = None) -> list[dict]: ...
    async def complete(self, chore_id: int, user_id: int, next_due: str | None) -> None: ...
    async def remove(self, chore_id: int) -> None: ...
    async def search(self, prefix: str) -> list[dict]: ...      # for autocomplete
    async def stats(self, since_iso: str) -> dict[str, int]: ...
