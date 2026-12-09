"""/on, /off, /toggle <device> with autocomplete from config.devices. Call
homeassistant.turn_on/off/toggle, then read back state and reply.
"""
from __future__ import annotations

from discord.ext import commands


class DevicesCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    # TODO(codex): implement commands described in the module docstring and SPEC.md


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(DevicesCog(bot))
