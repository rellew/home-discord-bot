import json
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest

from bot.app import HomeBot
from bot.config import Config, Device, Person
from bot.ha_client import HAError


@pytest.fixture
def make_bot(tmp_path):
    def make(**changes):
        values = {
            "discord_token": "secret-token", "guild_id": 1, "home_channel_id": 2, "allowed_user_ids": frozenset({42}),
            "ha_url": "http://localhost", "ha_token": "", "timezone": "UTC", "reminder_time": "09:00",
            "people": (Person("Kile", 42),), "db_path": str(tmp_path / "bot.db"),
            "feed_path": str(tmp_path / "home.json"),
        }
        bot = HomeBot(Config(**values | changes))
        bot.tree.sync = AsyncMock()
        return bot
    return make


async def test_feed_lists_chores_and_completions(make_bot, tmp_path):
    today = datetime.now(UTC).date()
    async with make_bot() as bot:
        await bot.setup_hook()
        for title, days in [("Late", -1), ("Now", 0), ("Soon", 14), ("Far", 15)]:
            await bot.store.add(title, "both", "daily", (today + timedelta(days=days)).isoformat())
        await bot.store.complete(1, 42, today.isoformat())
        cog = bot.get_cog("FeedCog")
        bot.is_ready = lambda: False
        await cog.write.coro(cog)
        assert not (tmp_path / "home.json").exists()
        bot.is_ready = lambda: True
        await cog.write.coro(cog)

    raw = (tmp_path / "home.json").read_text()
    feed = json.loads(raw)
    assert "secret-token" not in raw
    assert [(c["title"], c["overdue"]) for c in feed["chores"]] == [("Late", False), ("Now", False), ("Soon", False)]
    assert [(d["title"], d["by"]) for d in feed["done"]] == [("Late", "Kile")]
    assert (feed["homeAssistant"], feed["devices"], feed["tv"]) == ("off", [], None)


async def test_feed_reports_home_assistant(make_bot):
    changes = {"ha_token": "t", "devices": (Device("Lamp", "light.lamp"),), "tv_media_player": "media_player.tv"}
    async with make_bot(**changes) as bot:
        await bot.setup_hook()
        await bot.store.add("Late", "both", "daily", "2020-01-01")
        bot.ha.get_states = AsyncMock(return_value=[
            {"entity_id": "light.lamp", "state": "on"},
            {"entity_id": "media_player.tv", "state": "playing", "attributes": {"app_name": "Netflix"}},
        ])
        cog = bot.get_cog("FeedCog")
        feed = await cog.snapshot()
        assert feed["homeAssistant"] == "ok"
        assert feed["devices"] == [{"name": "Lamp", "state": "on"}]
        assert feed["tv"] == {"state": "playing", "app": "Netflix"}
        assert feed["chores"][0]["overdue"] is True

        bot.ha.get_states.side_effect = HAError("down")
        feed = await cog.snapshot()
        assert feed["homeAssistant"] == "unreachable" and len(feed["chores"]) == 1
