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
    channels = [
        {"id": "20", "name": "private", "type": 0, "position": 0},
        {"id": "21", "name": "home", "type": 0, "position": 1},
        {"id": "22", "name": "Voice", "type": 2, "position": 2},
    ]
    can_manage = []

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
            case "/users/@me":
                return {"id": "9"}
            case "/guilds/1/channels" if body:
                if not can_manage:
                    can_manage.append(True)  # the person opens the link after the first refusal
                    raise setup.ApiError(403)
                channels.append({"id": str(30 + len(channels)), "position": 9, **body})
                return channels[-1]
            case "/guilds/1/channels":
                return list(channels)
            case "/channels/34/messages":
                posts.append(body)
                return {}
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

    def go(answers, secrets, **options):
        answers, secrets = iter(answers), iter(secrets)
        monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
        monkeypatch.setattr("getpass.getpass", lambda prompt="": next(secrets))
        setup.main(**options)
        assert list(answers) == [] and list(secrets) == []
        return path
    go.posts = posts
    go.channels = channels
    return go


def test_chores_only_then_adds_home_assistant(run):
    path = run(
        ["", "", "ki", "1", "Kile", "nobody", "sam", "1", "both", "Sam", "", "1", "2", "", "", "n"], ["bad", " good\n"],
    )
    config = load_config(str(path))
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert (config.guild_id, config.home_channel_id, config.allowed_user_ids) == (1, 21, {42, 43})
    assert [person.name for person in config.people] == ["Kile", "Sam"]
    assert (config.timezone, config.reminder_time, config.ha_enabled) == ("America/New_York", "09:00", False)
    assert len(run.posts) == 1

    run(
        ["", "", "ki", "1", "Kile", "", "2", "Nowhere/Land", "", "9am", "18:30", "y", "http://ha:8123", "y",
         "http://ha:8123/", "y", "1", "lamp", "y", "1", "1"],
        ["", "wrong", "ha-token"],
    )
    config = load_config(str(path))
    assert json.loads(path.read_text())["discord_token"] == "good"
    assert config.ha_enabled and config.reminder_time == "18:30"
    assert [(device.name, device.entity_id) for device in config.devices] == [("lamp", "switch.plug")]
    assert (config.tv_media_player, config.tv_remote) == ("media_player.tv", "remote.tv")


def test_makes_private_channels_once(run):
    path = run(["y", "", "ki", "1", "Kile", "", "y", "y", "", "", "n"], ["good"])
    made = run.channels[3:]
    assert [(c["name"], c["type"], c.get("parent_id")) for c in made] == [
        ("Home", 4, None), ("start-here", 0, "33"), ("chores", 0, "33"), ("house", 0, "33"),
    ]
    for channel in made:
        assert [(o["id"], o.get("deny")) for o in channel["permission_overwrites"]] == [
            ("1", "1024"), ("9", None), ("42", None),
        ]
    assert load_config(str(path)).home_channel_id == 35
    assert len(run.posts) == 1

    run(["n"], [], only_channels=True)
    assert len(run.channels) == 7 and len(run.posts) == 1


def test_adds_channels_to_an_existing_install_or_skips(run):
    path = run(["", "", "ki", "1", "Kile", "", "2", "", "", "n"], ["good"])
    run(["n", ""], [], only_channels=True)
    assert load_config(str(path)).home_channel_id == 21
    run(["n"], [], only_channels=True)
    config = load_config(str(path))
    assert (config.home_channel_id, config.discord_token) == (35, "good")
    assert run.channels[-1]["permission_overwrites"] == []
