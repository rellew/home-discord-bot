import json
import stat
from urllib.parse import parse_qs, urlsplit

import pytest

from bot import setup
from bot.config import load_config


@pytest.fixture
def run(monkeypatch, tmp_path):
    """Run setup against a stand-in for Discord and Home Assistant."""
    path = tmp_path / "options.json"
    monkeypatch.setenv("BOT_OPTIONS_FILE", str(path))
    posts = []

    def request(url, auth, body=None):
        if url.startswith("http://ha:8123"):
            if auth != "Bearer ha-token":
                raise setup.ApiError(401)
            return [
                {"entity_id": "switch.plug", "attributes": {"friendly_name": "Plug"}},
                {"entity_id": "sensor.x", "attributes": {}},
                {"entity_id": "media_player.tv", "attributes": {}},
                {"entity_id": "remote.tv", "attributes": {}},
            ]
        if auth != "Bot good":
            raise setup.ApiError(401)
        part = urlsplit(url)
        match part.path.removeprefix("/api/v10"):
            case "/applications/@me":
                return {"id": "9", "name": "House"}
            case "/users/@me/guilds":
                return [{"id": "1", "name": "Home"}]
            case "/guilds/1/channels":
                return [
                    {"id": "20", "name": "private", "type": 0, "position": 0},
                    {"id": "21", "name": "home", "type": 0, "position": 1},
                    {"id": "22", "name": "Voice", "type": 2, "position": 2},
                ]
            case "/guilds/1/members/search":
                users = [
                    {"id": "42", "username": "kile"}, {"id": "43", "username": "sam", "global_name": "Sam"},
                    {"id": "44", "username": "kilebot", "bot": True},
                ]
                query = parse_qs(part.query)["query"][0]
                return [{"user": user} for user in users if user["username"].startswith(query)]
            case "/channels/20/messages":
                raise setup.ApiError(403)
            case "/channels/21/messages":
                posts.append(body)
                return {}
        raise AssertionError(url)

    monkeypatch.setattr(setup, "request", request)

    def go(answers, secrets):
        answers, secrets = iter(answers), iter(secrets)
        monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
        monkeypatch.setattr("getpass.getpass", lambda prompt="": next(secrets))
        setup.main()
        assert list(answers) == [] and list(secrets) == []
        return path
    go.posts = posts
    return go


def test_chores_only_then_adds_home_assistant(run):
    path = run(
        ["", "1", "2", "ki", "1", "Kile", "nobody", "sam", "1", "both", "Sam", "", "", "", "n"], ["bad", " good\n"],
    )
    config = load_config(str(path))
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert (config.guild_id, config.home_channel_id, config.allowed_user_ids) == (1, 21, {42, 43})
    assert [person.name for person in config.people] == ["Kile", "Sam"]
    assert (config.timezone, config.reminder_time, config.ha_enabled) == ("America/New_York", "09:00", False)
    assert len(run.posts) == 1

    run(
        ["", "2", "ki", "1", "Kile", "", "Nowhere/Land", "", "9am", "18:30", "y", "http://ha:8123", "y",
         "http://ha:8123/", "y", "1", "lamp", "y", "1", "1"],
        ["", "wrong", "ha-token"],
    )
    config = load_config(str(path))
    assert json.loads(path.read_text())["discord_token"] == "good"
    assert config.ha_enabled and config.reminder_time == "18:30"
    assert [(device.name, device.entity_id) for device in config.devices] == [("lamp", "switch.plug")]
    assert (config.tv_media_player, config.tv_remote) == ("media_player.tv", "remote.tv")
