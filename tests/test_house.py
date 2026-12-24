import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from bot.app import HomeBot, UserError
from bot.config import Person, load_config
from bot.house import PERMISSIONS, free_name


@pytest.fixture
def start(monkeypatch, tmp_path):
    options = tmp_path / "options.json"
    options.write_text(json.dumps({"discord_token": "t"}))
    monkeypatch.setenv("BOT_DB_PATH", str(tmp_path / "bot.db"))

    async def make(**extra):
        if extra:
            options.write_text(json.dumps({"discord_token": "t", **extra}))
        bot = HomeBot(load_config(str(options)))
        bot.tree.sync = AsyncMock()
        await bot.setup_hook()
        cog = bot.get_cog("HouseCog")
        cog.settle.cancel()
        return bot, cog
    make.reload = lambda: load_config(str(options))
    return make


def make_guild(allowed=PERMISSIONS):
    guild = MagicMock(id=1, owner_id=42, system_channel=None)
    guild.owner = SimpleNamespace(display_name="Kile")
    guild.me.guild_permissions = allowed
    channels = {}

    def create(name, **options):
        channel = MagicMock(spec=discord.TextChannel, id=100 + len(channels), made=options)
        channel.name = name
        channel.permissions_for.return_value = discord.Permissions(view_channel=True, send_messages=True)
        channels[channel.id] = channel
        return channel
    guild.create_category = AsyncMock(side_effect=create)
    guild.create_text_channel = AsyncMock(side_effect=create)
    guild.get_channel = channels.get
    guild.text_channels = []
    guild.channels_made, guild.add = channels, create
    return guild


def use(bot, guild, humans):
    bot._connection._guilds = {1: guild}
    bot.get_cog("HouseCog")._humans = AsyncMock(return_value=humans)


async def test_sets_up_a_house_of_two_and_does_it_once(start):
    bot, cog = await start()
    bot._connection.application_id = 9
    bot._connection._guilds = {}
    assert not await cog._settle()
    assert "https://discord.com/oauth2/authorize?client_id=9" in cog._said
    bot.tree.sync.assert_not_awaited()

    guild = make_guild()
    use(bot, guild, {42: "Kile", 43: "Sam"})
    assert await cog._settle()
    bot.tree.sync.assert_awaited_once()
    assert [channel.name for channel in guild.channels_made.values()] == ["Home", "start-here", "chores", "house"]
    assert bot.config.allowed_user_ids == {42, 43}
    assert bot.config.home_channel_id == 102
    for channel in guild.channels_made.values():
        seen = {getattr(target, "id", None): over for target, over in channel.made["overwrites"].items()}
        assert seen[guild.default_role.id].view_channel is False
        assert seen[42].view_channel and seen[43].send_messages
    text = guild.channels_made[101].send.await_args.args[0]
    assert "<@42> <@43>" in text and "<#102>" in text

    assert await cog._settle()
    assert len(guild.channels_made) == 4 and guild.channels_made[101].send.await_count == 1
    assert start.reload() == bot.config
    await bot.close()


@pytest.mark.parametrize("humans", [{}, {42: "Kile"}, {42: "Kile", 43: "Sam", 44: "Friend"}])
async def test_never_guesses_who_lives_there_in_other_servers(start, humans):
    bot, cog = await start()
    use(bot, make_guild(), humans)
    assert await cog._settle()
    assert bot.config.people == (Person("Kile", 42),)
    await bot.close()


async def test_moves_an_earlier_install_over_after_one_click(start):
    bot, cog = await start(
        guild_id="1", home_channel_id="100", allowed_user_ids=["42", "43"], timezone="America/New_York",
        people=[{"name": "K", "discord_user_id": "42"}, {"name": "S", "discord_user_id": "43"}],
    )
    bot._connection.application_id = 9
    guild = make_guild(discord.Permissions(send_messages=True))
    old = guild.add("general")
    use(bot, guild, {})
    assert not await cog._settle()
    assert not await cog._settle()
    old.send.assert_awaited_once()
    assert len(guild.channels_made) == 1 and bot.config.home_channel_id == 100

    guild.me.guild_permissions = PERMISSIONS
    assert await cog._settle()
    old.send.return_value.delete.assert_awaited_once()
    assert bot.config.home_channel_id == 103
    assert [person.name for person in bot.config.people] == ["K", "S"]
    assert start.reload() == bot.config
    await bot.close()


async def test_only_the_reminder_channel_comes_back_when_deleted(start):
    bot, cog = await start()
    guild = make_guild()
    use(bot, guild, {42: "Kile"})
    await cog._settle()
    del guild.channels_made[102], guild.channels_made[103]
    assert await cog._settle()
    assert [channel.name for channel in guild.channels_made.values()] == ["Home", "start-here", "chores"]
    assert guild.get_channel(bot.config.home_channel_id).name == "chores"
    await bot.close()


async def test_household_and_reminder_commands(start):
    bot, cog = await start()
    guild = make_guild()
    use(bot, guild, {42: "Kile"})
    await cog._settle()
    sam = SimpleNamespace(id=43, display_name="kile", bot=False)
    interaction = SimpleNamespace(guild=guild, response=AsyncMock(), followup=AsyncMock())
    await cog.add.callback(cog, interaction, sam)
    assert bot.config.people[1] == Person("kile 2", 43) and 43 in bot.config.allowed_user_ids
    guild.channels_made[102].set_permissions.assert_awaited_once()
    for person, error in [(sam, "already"), (SimpleNamespace(id=5, bot=True), "Bots")]:
        with pytest.raises(UserError, match=error):
            await cog.add_person(guild, person)

    await cog.remove.callback(cog, interaction, sam)
    assert bot.config.allowed_user_ids == {42}
    guild.channels_made[102].set_permissions.assert_awaited_with(sam, overwrite=None)
    with pytest.raises(UserError, match="owner"):
        await cog.remove.callback(cog, interaction, SimpleNamespace(id=42))

    await cog.reminder.callback(cog, interaction, "7:30", "America/New_York")
    chores = bot.get_cog("ChoresCog")
    assert (chores.reminder_time.isoformat(), str(chores.zone)) == ("07:30:00", "America/New_York")
    for time, zone in [("25:00", None), ("9am", None), ("9:5", None), ("09:00", "Nowhere/Land")]:
        with pytest.raises(UserError):
            await cog.reminder.callback(cog, interaction, time, zone)
    assert start.reload() == bot.config
    await bot.close()


def test_free_name():
    people = [Person("Sam", 1), Person("sam 2", 2)]
    assert free_name("Sam", people) == "Sam 3"
    assert free_name("both", []) == "both 2"
    assert len(free_name("x" * 200, [])) <= 100
