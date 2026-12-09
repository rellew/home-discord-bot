from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord
import pytest
from aiohttp import web

from bot.app import HomeBot
from bot.config import Config, Device


@pytest.fixture
def config(tmp_path):
    return Config(
        discord_token="unused", guild_id=1, home_channel_id=2, allowed_user_ids=frozenset({42}),
        ha_url="http://localhost", ha_token="test-token", timezone="UTC", reminder_time="09:00",
        devices=(Device("Plug", "switch.plug"),), db_path=str(tmp_path / "chores.db"),
    )


async def test_setup_registers_guild_commands(config):
    async with HomeBot(config) as bot:
        bot.tree.sync = AsyncMock()
        await bot.setup_hook()
        guild = discord.Object(id=config.guild_id)
        bot.tree.sync.assert_awaited_once_with(guild=guild)
        assert bot.tree.get_commands() == []
        assert {command.name for command in bot.tree.get_commands(guild=guild)} == {
            "home", "on", "off", "toggle", "tv", "chore",
        }
        chores = bot.tree.get_command("chore", guild=guild)
        assert {command.name for command in chores.commands} == {"add", "list", "done", "remove", "stats"}


async def test_device_command_calls_ha_and_reports_state(config):
    events = []

    async def turn_on(request):
        events.append(request.headers["Authorization"])
        events.append(await request.json())
        return web.json_response([])

    async def read_state(request):
        events.append(request.match_info["entity_id"])
        return web.json_response({"state": "on"})

    app = web.Application()
    app.router.add_post("/api/services/homeassistant/turn_on", turn_on)
    app.router.add_get("/api/states/{entity_id}", read_state)
    runner = web.AppRunner(app)
    await runner.setup()
    try:
        await web.TCPSite(runner, "127.0.0.1", 0).start()
        port = runner.addresses[0][1]
        async with HomeBot(replace(config, ha_url=f"http://127.0.0.1:{port}")) as bot:
            bot.tree.sync = AsyncMock()
            await bot.setup_hook()
            cog = bot.get_cog("DevicesCog")
            interaction = SimpleNamespace(response=AsyncMock(), followup=AsyncMock())
            await cog.on.callback(cog, interaction, "plug")

            interaction.response.defer.assert_awaited_once_with(ephemeral=True, thinking=True)
            interaction.followup.send.assert_awaited_once_with("Plug is **on**.", ephemeral=True)
            assert events == ["Bearer test-token", {"entity_id": "switch.plug"}, "switch.plug"]
    finally:
        await runner.cleanup()
