"""SQLite persistence for chores. Use the stdlib sqlite3 via asyncio.to_thread."""
from __future__ import annotations

import asyncio
import sqlite3
from collections.abc import Callable
from contextlib import closing
from datetime import UTC, datetime

SCHEMA = """
CREATE TABLE IF NOT EXISTS chores (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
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
CREATE TABLE IF NOT EXISTS digests (
    day TEXT PRIMARY KEY
);
"""


class ChoreStore:
    def __init__(self, path: str) -> None:
        self.path = path

    async def _run[T](self, operation: Callable[[sqlite3.Connection], T]) -> T:
        def execute() -> T:
            with closing(sqlite3.connect(self.path)) as db, db:
                db.row_factory = sqlite3.Row
                db.execute("PRAGMA foreign_keys = ON")
                return operation(db)

        return await asyncio.to_thread(execute)

    async def init(self) -> None:
        await self._run(lambda db: db.executescript(SCHEMA))

    async def add(self, title: str, assignee: str, every: str, first_due: str) -> int:
        def insert(db: sqlite3.Connection) -> int:
            cursor = db.execute(
                "INSERT INTO chores (title, assignee, every, next_due, created_at) VALUES (?, ?, ?, ?, ?)",
                (title, assignee, every, first_due, datetime.now(UTC).isoformat()),
            )
            return cursor.lastrowid

        return await self._run(insert)

    async def get(self, chore_id: int) -> dict | None:
        def select(db: sqlite3.Connection) -> dict | None:
            row = db.execute("SELECT * FROM chores WHERE id = ?", (chore_id,)).fetchone()
            return dict(row) if row else None

        return await self._run(select)

    async def list_due(self, on_or_before: str, assignee: str | None = None) -> list[dict]:
        def select(db: sqlite3.Connection) -> list[dict]:
            rows = db.execute(
                """SELECT * FROM chores WHERE next_due <= ?
                   AND (? IS NULL OR assignee = ? OR (assignee = 'both' AND ? <> 'both'))
                   ORDER BY next_due, id""",
                (on_or_before, assignee, assignee, assignee),
            )
            return [dict(row) for row in rows]

        return await self._run(select)

    async def complete(
        self, chore_id: int, user_id: int, next_due: str | None, *, expected_due: str | None = None,
    ) -> bool:
        def update(db: sqlite3.Connection) -> bool:
            cursor = db.execute(
                """UPDATE chores SET next_due = ?
                   WHERE id = ? AND next_due IS NOT NULL AND (? IS NULL OR next_due = ?)""",
                (next_due, chore_id, expected_due, expected_due),
            )
            if not cursor.rowcount:
                return False
            db.execute(
                "INSERT INTO completions (chore_id, done_by, done_at) VALUES (?, ?, ?)",
                (chore_id, user_id, datetime.now(UTC).isoformat()),
            )
            return True

        return await self._run(update)

    async def remove(self, chore_id: int) -> bool:
        return await self._run(lambda db: bool(db.execute("DELETE FROM chores WHERE id = ?", (chore_id,)).rowcount))

    async def search(self, prefix: str, *, include_done: bool = False) -> list[dict]:
        def select(db: sqlite3.Connection) -> list[dict]:
            rows = db.execute(
                """SELECT * FROM chores WHERE (? OR next_due IS NOT NULL)
                   ORDER BY next_due IS NULL, next_due, id""",
                (include_done,),
            )
            match = prefix.strip().casefold()
            return [dict(row) for row in rows if row["title"].casefold().startswith(match)][:25]

        return await self._run(select)

    async def stats(self, since_iso: str) -> dict[str, int]:
        def count(db: sqlite3.Connection) -> dict[str, int]:
            rows = db.execute(
                "SELECT done_by, COUNT(*) AS total FROM completions WHERE done_at >= ? GROUP BY done_by",
                (since_iso,),
            )
            return {str(row["done_by"]): row["total"] for row in rows}

        return await self._run(count)

    async def recent_completions(self, limit: int) -> list[dict]:
        def select(db: sqlite3.Connection) -> list[dict]:
            rows = db.execute(
                """SELECT chores.title, completions.done_by, completions.done_at
                   FROM completions JOIN chores ON chores.id = completions.chore_id
                   ORDER BY completions.id DESC LIMIT ?""",
                (limit,),
            )
            return [dict(row) for row in rows]

        return await self._run(select)

    async def mark_nudged(self, chore_ids: list[int], day: str) -> None:
        await self._run(lambda db: db.executemany(
            "UPDATE chores SET last_nudged = ? WHERE id = ?",
            [(day, chore_id) for chore_id in chore_ids],
        ))

    async def digest_sent(self, day: str) -> bool:
        return await self._run(
            lambda db: db.execute("SELECT 1 FROM digests WHERE day = ?", (day,)).fetchone() is not None,
        )

    async def mark_digest_sent(self, day: str) -> None:
        await self._run(lambda db: db.execute("INSERT OR IGNORE INTO digests (day) VALUES (?)", (day,)))
