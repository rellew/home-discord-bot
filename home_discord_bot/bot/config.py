"""Load options from /data/options.json (in HA) or local_options.json (dev)."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Device:
    name: str
    entity_id: str


@dataclass(frozen=True)
class Person:
    name: str
    discord_user_id: int


@dataclass(frozen=True)
class Config:
    discord_token: str
    guild_id: int
    home_channel_id: int
    allowed_user_ids: frozenset[int]
    ha_url: str
    ha_token: str
    timezone: str
    reminder_time: str
    devices: tuple[Device, ...] = field(default_factory=tuple)
    people: tuple[Person, ...] = field(default_factory=tuple)
    tv_media_player: str | None = None
    tv_remote: str | None = None
    db_path: str = "/data/bot.db"

    def device(self, name: str) -> Device | None:
        """Case-insensitive alias lookup."""
        # TODO(codex): implement
        raise NotImplementedError


def load_config(path: str | None = None) -> Config:
    """Read the options file and return a validated Config.

    Order: explicit path, $BOT_OPTIONS_FILE, ./local_options.json.
    Convert ID strings to int. Raise a clear error naming any missing key.
    Never print token values.
    """
    path = path or os.environ.get("BOT_OPTIONS_FILE") or "local_options.json"
    raw = json.loads(Path(path).read_text())
    # TODO(codex): build and validate Config from raw
    raise NotImplementedError(raw.keys())
