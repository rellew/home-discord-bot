"""Load options from /data/options.json (in HA) or local_options.json (dev)."""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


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
    feed_path: str | None = None

    @property
    def ha_enabled(self) -> bool:
        """Without a Home Assistant token, the bot offers chores only."""
        return bool(self.ha_token)

    def device(self, name: str) -> Device | None:
        """Case-insensitive alias lookup."""
        name = name.strip().casefold()
        return next((device for device in self.devices if device.name.casefold() == name), None)


class ConfigError(ValueError):
    """Configuration error whose message contains option names only."""


def _text(value: object, key: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"Set {key} to a nonempty string.")
    return value.strip()


def _id(value: object, key: str) -> int:
    if isinstance(value, (str, int)) and not isinstance(value, bool):
        try:
            result = int(value)
            if 0 < result < 2**63:
                return result
        except ValueError:
            pass
    raise ConfigError(f"Set {key} to a valid positive Discord ID.")


def _items(value: object, key: str) -> list:
    if not isinstance(value, list):
        raise ConfigError(f"Set {key} to a list.")
    return value


def _entity(value: object, key: str, domain: str = "") -> str:
    entity = _text(value, key)
    if not re.fullmatch(r"[a-z0-9_]+\.[a-z0-9_]+", entity) or (domain and not entity.startswith(domain + ".")):
        raise ConfigError(f"Set {key} to a valid Home Assistant entity ID.")
    return entity


def _named_items(raw: dict, key: str):
    names = set()
    for item in _items(raw.get(key, []), key):
        if not isinstance(item, dict):
            raise ConfigError(f"Each entry in {key} must be an object.")
        name = _text(item.get("name"), f"{key}.name")
        normalized = name.casefold()
        if len(name) > 100 or normalized in names or (key == "people" and normalized == "both"):
            raise ConfigError(f"Use unique names of at most 100 characters in {key}.")
        names.add(normalized)
        yield name, item


def load_config(path: str | None = None) -> Config:
    """Load options from an explicit path, BOT_OPTIONS_FILE, or local_options.json."""
    path = path or os.environ.get("BOT_OPTIONS_FILE") or "local_options.json"
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (ValueError, OSError):
        raise ConfigError("Could not read a valid JSON options file. Check BOT_OPTIONS_FILE.") from None
    if not isinstance(raw, dict):
        raise ConfigError("The options file must contain a JSON object.")

    timezone = _text(raw.get("timezone", "UTC"), "timezone")
    try:
        ZoneInfo(timezone)
    except (ValueError, ZoneInfoNotFoundError):
        raise ConfigError("Set timezone to an IANA name such as America/New_York.") from None
    reminder = _text(raw.get("reminder_time", "09:00"), "reminder_time")
    if not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", reminder):
        raise ConfigError("Set reminder_time in 24-hour HH:MM format.")

    ha_url = _text(raw.get("ha_url", "http://homeassistant:8123"), "ha_url")
    try:
        url = urlsplit(ha_url)
        if url.scheme not in ("http", "https") or not url.hostname or url.username or url.query or url.fragment:
            raise ValueError
        _ = url.port
    except ValueError:
        raise ConfigError("Set ha_url to a valid HTTP or HTTPS base URL without credentials.") from None

    return Config(
        discord_token=_text(raw.get("discord_token"), "discord_token"),
        guild_id=_id(raw.get("guild_id"), "guild_id"),
        home_channel_id=_id(raw.get("home_channel_id"), "home_channel_id"),
        allowed_user_ids=frozenset(
            _id(value, "allowed_user_ids") for value in _items(raw.get("allowed_user_ids"), "allowed_user_ids")
        ),
        ha_url=ha_url,
        ha_token=_text(raw["ha_token"], "ha_token") if raw.get("ha_token") else "",
        timezone=timezone,
        reminder_time=reminder,
        devices=tuple(
            Device(name, _entity(item.get("entity_id"), "devices.entity_id"))
            for name, item in _named_items(raw, "devices")
        ),
        people=tuple(
            Person(name, _id(item.get("discord_user_id"), "people.discord_user_id"))
            for name, item in _named_items(raw, "people")
        ),
        tv_media_player=_entity(raw["tv_media_player"], "tv_media_player", "media_player")
        if raw.get("tv_media_player") else None,
        tv_remote=_entity(raw["tv_remote"], "tv_remote", "remote") if raw.get("tv_remote") else None,
        db_path=os.environ.get("BOT_DB_PATH") or "/data/bot.db",
        feed_path=os.environ.get("BOT_FEED_PATH") or None,
    )
