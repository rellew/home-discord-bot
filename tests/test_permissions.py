from bot.app import is_allowed
from bot.config import Config


def make(ids):
    return Config(
        discord_token="x", guild_id=1, home_channel_id=2, allowed_user_ids=frozenset(ids),
        ha_url="http://ha", ha_token="t", timezone="UTC", reminder_time="09:00",
    )


def test_allowed():
    assert is_allowed(42, make({42}))


def test_denied():
    assert not is_allowed(7, make({42}))


async def test_discord_interaction_gate():
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    import discord

    from bot.app import HomeBot

    bot = HomeBot(make({42}))
    interaction = SimpleNamespace(
        guild_id=1, user=SimpleNamespace(id=42), type=discord.InteractionType.application_command,
        response=AsyncMock(),
    )
    assert await bot.check_access(interaction)
    interaction.response.send_message.assert_not_awaited()

    interaction.user.id = 7
    assert not await bot.check_access(interaction)
    interaction.response.send_message.assert_awaited_once_with(
        "Only people who live here can use this bot. Someone who does can add you with /household add.",
        ephemeral=True,
    )

    interaction.type = discord.InteractionType.autocomplete
    assert not await bot.check_access(interaction)
    interaction.response.autocomplete.assert_awaited_once_with([])

    interaction.user.id = 42
    interaction.guild_id = 2
    assert not bot.allows(interaction)
