"""Chore management and the daily Discord digest."""
from __future__ import annotations

import logging
from datetime import UTC, date, datetime, time, timedelta
from itertools import batched
from zoneinfo import ZoneInfo

import discord
from discord import app_commands
from discord.ext import commands, tasks

from ..app import HomeBot, UserError
from ..schedule import first_due, next_due, parse_every, suggest_every

log = logging.getLogger(__name__)


def chore_line(chore: dict) -> str:
    title = discord.utils.escape_markdown(chore["title"])
    return f"#{chore['id']} **{title}** · due {chore['next_due']}"


class ChoreDone(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"home-chore:done:(?P<id>[0-9]+):(?P<due>[0-9]{4}-[0-9]{2}-[0-9]{2})",
):
    def __init__(self, chore_id: int, due: str) -> None:
        super().__init__(discord.ui.Button(
            label=f"Done #{chore_id}", custom_id=f"home-chore:done:{chore_id}:{due}", style=discord.ButtonStyle.success,
        ))
        self.chore_id = chore_id
        self.due = due

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Button, match) -> ChoreDone:
        return cls(int(match["id"]), match["due"])

    async def callback(self, interaction: discord.Interaction) -> None:
        bot = interaction.client
        if not await bot.check_access(interaction):
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            await bot.get_cog("ChoresCog").finish(interaction, str(self.chore_id), self.due)
        except Exception as error:
            await bot.reply_error(interaction, error)


class ConfirmRemoval(discord.ui.View):
    def __init__(self, bot: HomeBot, user_id: int, chore_id: int) -> None:
        super().__init__(timeout=60)
        self.bot = bot
        self.user_id = user_id
        self.chore_id = chore_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if not await self.bot.check_access(interaction):
            return False
        if interaction.user.id == self.user_id:
            return True
        await interaction.response.send_message("Only the person who requested removal can confirm it.", ephemeral=True)
        return False

    @discord.ui.button(label="Remove chore", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.defer()
        removed = await self.bot.store.remove(self.chore_id)
        await interaction.edit_original_response(
            content="Chore removed." if removed else "That chore has already been removed.", view=None,
        )
        self.stop()

    @discord.ui.button(label="Cancel")
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.edit_message(content="Removal canceled.", view=None)
        self.stop()

    async def on_error(self, interaction: discord.Interaction, error: Exception, item: discord.ui.Item) -> None:
        await self.bot.reply_error(interaction, error)


class ChoresCog(commands.GroupCog, group_name="chore", group_description="Track household chores"):
    def __init__(self, bot: HomeBot) -> None:
        self.bot = bot
        self._digest_day: str | None = None

    @property
    def zone(self) -> ZoneInfo:
        return ZoneInfo(self.bot.config.timezone)

    @property
    def reminder_time(self) -> time:
        return time.fromisoformat(self.bot.config.reminder_time)

    async def cog_load(self) -> None:
        self.bot.add_dynamic_items(ChoreDone)
        self.digest.start()

    async def cog_unload(self) -> None:
        self.digest.cancel()
        self.bot.remove_dynamic_items(ChoreDone)

    def today(self) -> date:
        return datetime.now(self.zone).date()

    def _assignee(self, who: str) -> str:
        key = who.strip().casefold()
        if key == "both":
            return "both"
        for person in self.bot.config.people:
            if person.name.casefold() == key:
                return person.name
        raise UserError("Choose a configured person or both.")

    async def _people(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        if not self.bot.allows(interaction):
            return []
        names = ["both", *(person.name for person in self.bot.config.people)]
        return [
            app_commands.Choice(name=name, value=name) for name in names if current.casefold() in name.casefold()
        ][:25]

    async def _every(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        if not self.bot.allows(interaction):
            return []
        return [
            app_commands.Choice(name=label, value=rule) for label, rule in suggest_every(current, self.today())
        ][:25]

    async def _choices(
        self, interaction: discord.Interaction, current: str, *, include_done: bool = False,
    ) -> list[app_commands.Choice[str]]:
        if not self.bot.allows(interaction):
            return []
        return [
            app_commands.Choice(name=f"#{row['id']} {row['title']}"[:100], value=str(row["id"]))
            for row in await self.bot.store.search(current, include_done=include_done)
        ]

    async def _active(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        return await self._choices(interaction, current)

    async def _all(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        return await self._choices(interaction, current, include_done=True)

    async def _find(self, value: str) -> dict:
        try:
            chore_id = int(value)
        except ValueError:
            raise UserError("Select a chore from autocomplete or enter its numeric ID.") from None
        row = await self.bot.store.get(chore_id) if 0 < chore_id < 2**63 else None
        if row is None:
            raise UserError("That chore no longer exists.")
        return row

    @app_commands.command(description="Add a one-time or recurring chore")
    @app_commands.describe(
        title="What needs doing", who="Who does it",
        every="How often. Pick one, or type a number of days or a date like 2027-01-31",
    )
    @app_commands.autocomplete(who=_people, every=_every)
    async def add(self, interaction: discord.Interaction, title: str, who: str, every: str) -> None:
        title = " ".join(title.split())
        if not 1 <= len(title) <= 100:
            raise UserError("Enter a chore title of 1 to 100 characters.")
        assignee = self._assignee(who)
        try:
            rule = parse_every(every)
            today = self.today()
            due = first_due(rule, today)
            next_due(rule, due, today)
        except ValueError as error:
            raise UserError(str(error)) from None
        except OverflowError:
            raise UserError("Choose a shorter recurrence interval.") from None
        await interaction.response.defer(ephemeral=True, thinking=True)
        chore_id = await self.bot.store.add(title, assignee, every.strip().lower(), due.isoformat())
        await interaction.followup.send(f"Added chore #{chore_id}, due {due}.", ephemeral=True)

    @app_commands.command(name="list", description="List due and overdue chores by assignee")
    @app_commands.autocomplete(who=_people)
    async def list_chores(self, interaction: discord.Interaction, who: str | None = None) -> None:
        assignee = self._assignee(who) if who is not None else None
        await interaction.response.defer(ephemeral=True, thinking=True)
        rows = await self.bot.store.list_due(self.today().isoformat(), assignee)
        if not rows:
            await interaction.followup.send("No chores are due.", ephemeral=True)
            return
        await self._send_chores(interaction, rows)

    @app_commands.command(description="List chores coming up after today by assignee")
    @app_commands.describe(days="How many days ahead to look (default 14)")
    @app_commands.autocomplete(who=_people)
    async def upcoming(
        self, interaction: discord.Interaction, who: str | None = None, days: app_commands.Range[int, 1, 365] = 14,
    ) -> None:
        assignee = self._assignee(who) if who is not None else None
        await interaction.response.defer(ephemeral=True, thinking=True)
        today = self.today()
        through = (today + timedelta(days=days)).isoformat()
        rows = [row for row in await self.bot.store.list_due(through, assignee) if row["next_due"] > today.isoformat()]
        if not rows:
            period = "day" if days == 1 else f"{days} days"
            await interaction.followup.send(f"No chores are coming up in the next {period}.", ephemeral=True)
            return
        await self._send_chores(interaction, rows)

    async def _send_chores(self, interaction: discord.Interaction, rows: list[dict]) -> None:
        groups: dict[str, list[str]] = {}
        for row in rows:
            groups.setdefault(row["assignee"], []).append(chore_line(row))
        for person, lines in groups.items():
            label = discord.utils.escape_markdown(person)
            for page in batched(lines, 6):
                message = "\n".join((f"**{label}**", *page))
                await interaction.followup.send(message, ephemeral=True)

    async def finish(self, interaction: discord.Interaction, value: str, expected_due: str | None = None) -> None:
        row = await self._find(value)
        chore_id = row["id"]
        due = row["next_due"]
        if due is None or (expected_due is not None and due != expected_due):
            raise UserError("This occurrence has already been completed.")
        try:
            following = next_due(parse_every(row["every"]), date.fromisoformat(due), self.today())
        except OverflowError:
            raise UserError(
                "The next date is outside the calendar. Remove and re-add this chore with a shorter interval."
            ) from None
        saved = await self.bot.store.complete(
            chore_id, interaction.user.id, following.isoformat() if following else None, expected_due=due,
        )
        if not saved:
            raise UserError("This occurrence is no longer open.")
        message = f"Chore #{chore_id} completed."
        if following:
            message += f" Next due {following}."
        await interaction.followup.send(message, ephemeral=True)

    @app_commands.command(description="Mark a chore done")
    @app_commands.autocomplete(chore=_active)
    async def done(self, interaction: discord.Interaction, chore: str) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        await self.finish(interaction, chore)

    @app_commands.command(description="Remove a chore after confirmation")
    @app_commands.autocomplete(chore=_all)
    async def remove(self, interaction: discord.Interaction, chore: str) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        row = await self._find(chore)
        title = discord.utils.escape_markdown(row["title"])
        await interaction.followup.send(
            f"Remove **{title}** (#{row['id']}) and its completion history?",
            view=ConfirmRemoval(self.bot, interaction.user.id, row["id"]), ephemeral=True,
        )

    @app_commands.command(description="Show completions over the last 7 and 30 days")
    async def stats(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        now = datetime.now(UTC)
        week = await self.bot.store.stats((now - timedelta(days=7)).isoformat())
        month = await self.bot.store.stats((now - timedelta(days=30)).isoformat())
        names = {str(person.discord_user_id): person.name for person in self.bot.config.people}
        ids = dict.fromkeys((*names, *month))
        if not ids:
            await interaction.followup.send("No completions in the last 30 days.", ephemeral=True)
            return
        lines = [
            f"**{discord.utils.escape_markdown(names.get(user, f'<@{user}>'))}** · "
            f"{week.get(user, 0)} in 7 days, {month.get(user, 0)} in 30 days"
            for user in ids
        ]
        for page in batched(lines, 6):
            await interaction.followup.send("\n".join(page), ephemeral=True)

    @tasks.loop(minutes=1)
    async def digest(self) -> None:
        if self.bot.config.home_channel_id is None:
            return
        now = datetime.now(self.zone)
        day = now.date().isoformat()
        if self._digest_day == day or now.time() < self.reminder_time:
            return
        try:
            if not await self.bot.store.digest_sent(day):
                await self._send_digest(day)
                await self.bot.store.mark_digest_sent(day)
            self._digest_day = day
        except Exception as error:
            log.warning("Could not post the daily chore digest (%s). Will retry.", type(error).__name__)

    @digest.before_loop
    async def _wait_for_ready(self) -> None:
        await self.bot.wait_until_ready()

    async def _send_digest(self, day: str) -> None:
        rows = [row for row in await self.bot.store.list_due(day) if row["last_nudged"] != day]
        if not rows:
            return
        channel_id = self.bot.config.home_channel_id
        channel = self.bot.get_channel(channel_id) or await self.bot.fetch_channel(channel_id)
        if (
            not isinstance(channel, (discord.TextChannel, discord.Thread))
            or channel.guild.id != self.bot.config.guild_id
        ):
            raise RuntimeError("home_channel_id must identify a text channel in the configured guild.")
        people = self.bot.config.people
        for page in batched(rows, 5):
            lines = ["**Daily chores**"]
            view = discord.ui.View(timeout=None)
            mentions = set()
            for row in page:
                assignees = {p.discord_user_id for p in people if row["assignee"] in ("both", p.name)}
                mentions.update(assignees)
                tags = " ".join(f"<@{user}>" for user in sorted(assignees))
                lines.append(f"{chore_line(row)} {tags}".rstrip())
                view.add_item(ChoreDone(row["id"], row["next_due"]))
            await channel.send(
                "\n".join(lines), view=view,
                allowed_mentions=discord.AllowedMentions(users=[discord.Object(id=user) for user in mentions]),
            )
            await self.bot.store.mark_nudged([row["id"] for row in page], day)


async def setup(bot: HomeBot) -> None:
    await bot.add_cog(ChoresCog(bot))
