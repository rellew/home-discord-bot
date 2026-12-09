"""/home: one embed with every configured device state, TV power/app, and whether HA answered."""
from __future__ import annotations

from discord.ext import commands


class StatusCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    # TODO(codex): implement commands described in the module docstring and SPEC.md


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(StatusCog(bot))
