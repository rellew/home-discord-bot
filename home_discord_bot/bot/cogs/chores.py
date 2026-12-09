"""/chore group: add, list, done, remove (confirm button), stats. Plus a tasks.loop that posts the
daily digest at config.reminder_time in config.timezone, with a Done button per chore, and nudges
overdue chores at most once per day.
"""
from __future__ import annotations

from discord.ext import commands


class ChoresCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    # TODO(codex): implement commands described in the module docstring and SPEC.md


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(ChoresCog(bot))
