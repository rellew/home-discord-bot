import json
import stat

import pytest

from bot import setup
from bot.config import load_config


@pytest.fixture
def run(monkeypatch, tmp_path):
    """Run setup against a stand-in for Discord and Home Assistant."""
    path = tmp_path / "options.json"
    monkeypatch.setenv("BOT_OPTIONS_FILE", str(path))
    monkeypatch.setenv("BOT_DB_PATH", str(tmp_path / "bot.db"))

    def request(url, auth, body=None):
        if url == "http://ha:8123/api/states" and auth == "Bearer ha-token":
            return [
                {"entity_id": "switch.plug", "attributes": {"friendly_name": "Plug"}},
                {"entity_id": "sensor.x", "attributes": {}},
                {"entity_id": "media_player.tv", "attributes": {}},
                {"entity_id": "remote.tv", "attributes": {}},
            ]
        if url.endswith("/applications/@me") and auth == "Bot good":
            return {"id": "9", "name": "House"}
        raise setup.ApiError(401)

    monkeypatch.setattr(setup, "request", request)

    def go(answers, secrets, **options):
        answers, secrets = iter(answers), iter(secrets)
        monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
        monkeypatch.setattr("getpass.getpass", lambda prompt="": next(secrets))
        setup.main(**options)
        assert list(answers) == [] and list(secrets) == []
        return path
    return go


def test_token_is_the_only_question(run, monkeypatch):
    monkeypatch.setenv("BOT_TIMEZONE", "America/New_York")
    path = run([], ["bad", " good\n"])
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert json.loads(path.read_text()) == {"discord_token": "good"}
    config = load_config(str(path))
    assert (config.guild_id, config.people, config.ha_enabled) == (None, (), False)
    assert (config.timezone, config.reminder_time) == ("America/New_York", "09:00")


def test_home_assistant_keeps_the_token(run):
    run([], ["good"])
    path = run(
        ["http://ha:8123", "y", "http://ha:8123/", "y", "1", "lamp", "y", "1", "1"], ["wrong", "ha-token"], home=True,
    )
    config = load_config(str(path))
    assert config.discord_token == "good" and config.ha_enabled
    assert [(device.name, device.entity_id) for device in config.devices] == [("lamp", "switch.plug")]
    assert (config.tv_media_player, config.tv_remote) == ("media_player.tv", "remote.tv")


def test_giving_up_on_home_assistant_changes_nothing(run):
    path = run([], ["good"])
    before = path.read_text()
    with pytest.raises(SystemExit):
        run(["http://ha:8123", "n"], ["wrong"], home=True)
    assert path.read_text() == before
