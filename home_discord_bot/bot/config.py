"""Load options from /data/options.json (in HA) or local_options.json (dev)."""
from __future__ import annotations

import json
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

MAX_NAME = 100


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
    guild_id: int | None = None  # the bot fills in what is missing, see house.py
    home_channel_id: int | None = None
    allowed_user_ids: frozenset[int] = frozenset()
    ha_url: str = "http://homeassistant:8123"
    ha_token: str = ""
    timezone: str = "UTC"
    reminder_time: str = "09:00"
    devices: tuple[Device, ...] = field(default_factory=tuple)
    people: tuple[Person, ...] = field(default_factory=tuple)
    tv_media_player: str | None = None
    tv_remote: str | None = None
    db_path: str = "/data/bot.db"
    feed_path: str | None = None
    channels: Mapping[str, int] = MappingProxyType({})  # the ones the bot made, by name
    welcomed: bool = False

    @property
    def ha_enabled(self) -> bool:
        """Without a Home Assistant token, the bot offers chores only."""
        return bool(self.ha_token)

    def device(self, name: str) -> Device | None:
        """Case-insensitive alias lookup."""
        name = name.strip().casefold()
        return next((device for device in self.devices if device.name.casefold() == name), None)


def zone_or_none(name: str) -> ZoneInfo | None:
    try:
        return ZoneInfo(name)
    except (ValueError, OSError, ZoneInfoNotFoundError):
        return None


def settings_path(db_path: str) -> Path:
    return Path(db_path).with_name("house.json")


def read_settings(db_path: str) -> dict:
    """What the bot worked out or was told in Discord. It wins over the options file."""
    try:
        settings = json.loads(settings_path(db_path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (ValueError, OSError):
        raise ConfigError("Could not read house.json next to the database.") from None
    return settings if isinstance(settings, dict) else {}


def write_settings(db_path: str, settings: dict) -> None:
    path = settings_path(db_path)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(settings, indent=2), encoding="utf-8")
    os.replace(temporary, path)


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
        if len(name) > MAX_NAME or normalized in names or (key == "people" and normalized == "both"):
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

    db_path = os.environ.get("BOT_DB_PATH") or "/data/bot.db"
    raw |= read_settings(db_path)

    timezone = _text(raw.get("timezone") or os.environ.get("BOT_TIMEZONE") or "UTC", "timezone")
    if zone_or_none(timezone) is None:
        raise ConfigError("Set timezone to an IANA name such as America/New_York.")
    reminder = _text(raw.get("reminder_time") or "09:00", "reminder_time")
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
        guild_id=_id(raw["guild_id"], "guild_id") if raw.get("guild_id") else None,
        home_channel_id=_id(raw["home_channel_id"], "home_channel_id") if raw.get("home_channel_id") else None,
        allowed_user_ids=frozenset(
            _id(value, "allowed_user_ids") for value in _items(raw.get("allowed_user_ids") or [], "allowed_user_ids")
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
        db_path=db_path,
        channels=MappingProxyType(raw.get("channels") or {}),
        welcomed=bool(raw.get("welcomed")),
        feed_path=os.environ.get("BOT_FEED_PATH") or None,
    )
