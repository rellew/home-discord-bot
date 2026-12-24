"""Self-setup: join the server, find who lives there, make the channels and post how to use the bot.

What it works out is kept in the settings file next to the database, and people change it from Discord.
"""
from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands, tasks

from .app import HomeBot, UserError
from .config import MAX_NAME, Person, zone_or_none

log = logging.getLogger(__name__)

CATEGORY = "Home"
CHANNELS = {
    "start-here": "How to use the home bot",
    "chores": "The daily chore reminder posts here",
    "house": "Everything else about the house, and a place to use the bot's commands",
}
# What people and the bot need in the channels it makes.
CHANNEL_PERMISSIONS = discord.Permissions(
    view_channel=True, send_messages=True, embed_links=True, read_message_history=True,
)
# Manage Roles is what Discord requires to give one more person access to a private channel.
PERMISSIONS = discord.Permissions(CHANNEL_PERMISSIONS.value, manage_channels=True, manage_roles=True)


def invite_url(bot: HomeBot) -> str:
    return discord.utils.oauth_url(
        bot.application_id, permissions=PERMISSIONS, scopes=("bot", "applications.commands"),
    )


def welcome(channels: dict[str, int], reminder_time: str) -> str:
    return f"""**Welcome to the home bot**
Type `/` in any channel and pick a command. Only you see the replies.

- <#{channels["chores"]}> gets one reminder a day, at {reminder_time}. Press **Done** when you've finished a chore.
- `/chore add` adds a chore, and `/chore list` shows what's due.
- `/reminder` changes the time, and `/household` shows who can use the bot.
- `/help` shows everything it can do.

Someone missing? Pick them below and they can use the bot too."""


class AddPerson(discord.ui.View):
    """A people picker that keeps working after a restart."""

    def __init__(self, bot: HomeBot) -> None:
        super().__init__(timeout=None)
        self.bot = bot

    @discord.ui.select(
        cls=discord.ui.UserSelect, placeholder="Add someone who lives here", custom_id="home-household:add",
    )
    async def pick(self, interaction: discord.Interaction, select: discord.ui.UserSelect) -> None:
        if not await self.bot.check_access(interaction):
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        message = await self.bot.get_cog("HouseCog").add_person(interaction.guild, select.values[0])
        await interaction.followup.send(message, ephemeral=True)

    async def on_error(self, interaction: discord.Interaction, error: Exception, item: discord.ui.Item) -> None:
        await self.bot.reply_error(interaction, error)


class HouseCog(commands.Cog):
    household = app_commands.Group(name="household", description="Who can use the home bot")

    def __init__(self, bot: HomeBot) -> None:
        self.bot = bot
        self._said = ""
        self._request: discord.Message | None = None

    async def cog_load(self) -> None:
        self.bot.add_view(AddPerson(self.bot))
        self.settle.start()

    async def cog_unload(self) -> None:
        self.settle.cancel()

    # Self-setup

    @tasks.loop(seconds=10)
    async def settle(self) -> None:
        """Repeat until the house is set up, so an Authorize click is noticed without a restart."""
        try:
            if await self._settle():
                self._say("The house is ready.")
                self.settle.stop()
        except Exception as error:
            log.warning("Self-setup hit a problem (%s: %s). Will retry.", type(error).__name__, error)

    @settle.before_loop
    async def _wait_for_ready(self) -> None:
        await self.bot.wait_until_ready()

    def _say(self, message: str) -> None:
        if message != self._said:
            log.info(message)
            self._said = message

    async def _settle(self) -> bool:
        config = self.bot.config
        if config.guild_id is None:
            guild = next(iter(self.bot.guilds), None)
        else:
            guild = self.bot.get_guild(config.guild_id)
        if guild is None:
            self._say(f"Waiting to be added to a server. Open {invite_url(self.bot)}")
            return False
        if config.guild_id is None:
            self.bot.remember(guild_id=guild.id)
            await self.bot.sync_commands()

        if not self.bot.config.people:
            await self._find_people(guild)
        if not await self._make_channels(guild):
            return False
        if self._request is not None:
            try:
                await self._request.delete()
            except discord.HTTPException:
                pass
            self._request = None
        return True

    async def _find_people(self, guild: discord.Guild) -> None:
        """The owner lives here. In a server of two, so does the other person. Never assume it of a larger group."""
        found = {guild.owner_id: (guild.owner or await guild.fetch_member(guild.owner_id)).display_name}
        humans = await self._humans(guild)
        if len(humans) == 2 and guild.owner_id in humans:
            found |= humans
        people: list[Person] = []
        for user, name in found.items():
            people.append(Person(free_name(name, people), user))
        self.bot.remember(people=people)

    async def _humans(self, guild: discord.Guild) -> dict[int, str]:
        """List the server's people. Discord allows that only with the member list switched on, so borrow it."""
        app = await self.bot.application_info()
        before = app.flags
        wanted = discord.ApplicationFlags._from_value(before.value)
        wanted.gateway_guild_members_limited = True
        try:
            if before.value != wanted.value:
                app = await app.edit(flags=wanted)
            try:
                members = await self.bot.http.get_members(guild.id, 1000, None)
            finally:
                if before.value != wanted.value:
                    await app.edit(flags=before)
        except discord.HTTPException as error:
            log.info("Could not list the server's members (HTTP %s), so only its owner is added.", error.status)
            return {}
        return {
            int(user["id"]): member.get("nick") or user.get("global_name") or user["username"]
            for member in members if not (user := member["user"]).get("bot")
        }

    async def _make_channels(self, guild: discord.Guild) -> bool:
        have = dict(self.bot.config.channels)
        # A channel someone deleted stays deleted, except the one that reminders need.
        missing = [name for name in CHANNELS if name not in have]
        if "chores" in have and guild.get_channel(have["chores"]) is None:
            missing.append("chores")
        if missing:
            allowed = guild.me.guild_permissions
            if not (allowed.manage_channels and allowed.manage_roles):
                await self._ask_for_permission(guild)
                return False
            category = guild.get_channel(have.get("category", 0))
            if category is None:
                category = await guild.create_category(CATEGORY, overwrites=self._overwrites(guild))
                have["category"] = category.id
                self.bot.remember(channels=have)
            for name in missing:
                channel = await guild.create_text_channel(
                    name, category=category, topic=CHANNELS[name], overwrites=self._overwrites(guild),
                )
                have[name] = channel.id
                self.bot.remember(channels=have)
            self.bot.remember(home_channel_id=have["chores"])

        if not self.bot.config.welcomed:
            start = guild.get_channel(have["start-here"])
            if start is not None:
                people = self.bot.config.people
                tags = " ".join(f"<@{person.discord_user_id}>" for person in people)
                await start.send(
                    f"{tags}\n{welcome(have, self.bot.config.reminder_time)}", view=AddPerson(self.bot),
                    allowed_mentions=discord.AllowedMentions(
                        users=[discord.Object(person.discord_user_id) for person in people],
                    ),
                )
            self.bot.remember(welcomed=True)
        return True

    def _overwrites(self, guild: discord.Guild) -> dict:
        """Only the household sees these channels."""
        access = discord.PermissionOverwrite.from_pair(CHANNEL_PERMISSIONS, discord.Permissions.none())
        seen = {guild.default_role: discord.PermissionOverwrite(view_channel=False), guild.me: access}
        for person in self.bot.config.people:
            seen[discord.Object(person.discord_user_id, type=discord.Member)] = access
        return seen

    async def _ask_for_permission(self, guild: discord.Guild) -> None:
        url = invite_url(self.bot)
        self._say(f"Waiting for permission to make channels. Open {url}")
        if self._request is not None:
            return
        spots = [guild.get_channel(self.bot.config.home_channel_id or 0), guild.system_channel, *guild.text_channels]
        for channel in spots:
            if not isinstance(channel, discord.TextChannel):
                continue
            can = channel.permissions_for(guild.me)
            if can.view_channel and can.send_messages:
                view = discord.ui.View()
                view.add_item(discord.ui.Button(label="Authorize", url=url))
                self._request = await channel.send(
                    "I need permission to make my channels. Press the button, choose this server and authorize me. "
                    "I'll do the rest.", view=view,
                )
                return

    # Changes from Discord

    async def add_person(self, guild: discord.Guild, member: discord.Member | discord.User) -> str:
        config = self.bot.config
        if member.bot:
            raise UserError("Bots can't live here. Pick a person.")
        if any(person.discord_user_id == member.id for person in config.people):
            raise UserError("They can already use the bot.")
        person = Person(free_name(member.display_name, config.people), member.id)
        self.bot.remember(people=[*config.people, person])
        done = f"{discord.utils.escape_markdown(person.name)} can use the bot now."
        access = discord.PermissionOverwrite.from_pair(CHANNEL_PERMISSIONS, discord.Permissions.none())
        if not await self._set_access(guild, member, access):
            done += " I couldn't let them into the Home channels, so check those channels' permissions."
        return done

    async def _set_access(self, guild: discord.Guild, member, access: discord.PermissionOverwrite | None) -> bool:
        try:
            for channel_id in self.bot.config.channels.values():
                if channel := guild.get_channel(channel_id):
                    await channel.set_permissions(member, overwrite=access)
        except discord.HTTPException:
            return False
        return True

    @household.command(description="Let someone use the bot")
    async def add(self, interaction: discord.Interaction, person: discord.Member) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        await interaction.followup.send(await self.add_person(interaction.guild, person), ephemeral=True)

    @household.command(description="Stop someone using the bot")
    async def remove(self, interaction: discord.Interaction, person: discord.User) -> None:
        config = self.bot.config
        if person.id == interaction.guild.owner_id:
            raise UserError("The server's owner always lives here.")
        left = [entry for entry in config.people if entry.discord_user_id != person.id]
        if len(left) == len(config.people):
            raise UserError("They aren't in the household.")
        await interaction.response.defer(ephemeral=True, thinking=True)
        self.bot.remember(people=left)
        message = "They can't use the bot any more. Chores in their name stay until you remove them."
        if not await self._set_access(interaction.guild, person, None):
            message += " I couldn't take them out of the Home channels, so check those channels' permissions."
        await interaction.followup.send(message, ephemeral=True)

    @household.command(description="Show who can use the bot")
    async def show(self, interaction: discord.Interaction) -> None:
        names = "\n".join(
            f"**{discord.utils.escape_markdown(person.name)}** · <@{person.discord_user_id}>"
            for person in self.bot.config.people
        )
        await interaction.response.send_message(names or "Nobody yet.", ephemeral=True)

    @app_commands.command(description="Change when the daily chore reminder posts")
    @app_commands.describe(time="24-hour time, such as 09:00 or 18:30", timezone="Such as America/New_York")
    async def reminder(self, interaction: discord.Interaction, time: str, timezone: str | None = None) -> None:
        hour, _, minute = time.strip().partition(":")
        if not (hour.isdecimal() and minute.isdecimal() and len(minute) == 2 and int(hour) < 24 and int(minute) < 60):
            raise UserError("Use a 24-hour time, such as 09:00 or 18:30.")
        zone = timezone.strip() if timezone else self.bot.config.timezone
        if zone_or_none(zone) is None:
            raise UserError("Use a time zone name, such as America/New_York.")
        at = f"{int(hour):02}:{minute}"
        self.bot.remember(reminder_time=at, timezone=zone)
        await interaction.response.send_message(f"The reminder now posts at {at} ({zone}).", ephemeral=True)


def free_name(name: str, people: list[Person] | tuple[Person, ...]) -> str:
    """A name for chores that nobody else has. "both" already means a shared chore."""
    taken = {"both", *(person.name.casefold() for person in people)}
    base = name = " ".join(name.split())[:MAX_NAME - 4] or "Person"
    number = 2
    while name.casefold() in taken:
        name = f"{base} {number}"
        number += 1
    return name


async def setup(bot: HomeBot) -> None:
    await bot.add_cog(HouseCog(bot))
