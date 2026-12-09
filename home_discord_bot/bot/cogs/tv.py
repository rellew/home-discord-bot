"""/tv group: power, volume up|down|mute, app <name>, key <name>. media_player for
power/volume/select_source; remote.send_command for keys.
"""
from __future__ import annotations

from discord.ext import commands


class TvCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    # TODO(codex): implement commands described in the module docstring and SPEC.md


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(TvCog(bot))
