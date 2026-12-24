"""A short guide to the commands this installation offers."""
from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from ..app import HomeBot

CHORES = """**Chores**
`/chore list`: what's due today or late
`/chore upcoming`: what's coming up in the next two weeks
`/chore done`: tick one off (or press **Done** on the daily reminder)
`/chore add`: add one. Pick who does it and how often from the lists that pop up
`/chore remove`: delete one, after you confirm
`/chore stats`: how many each of you has done"""

SETTINGS = """**Settings**
`/reminder`: change when the daily reminder posts
`/household`: see, add or remove who can use the bot"""

HOUSE = """**House**
`/home`: what's on right now
`/on`, `/off`, `/toggle`: pick a light or plug"""

TV = """**TV**
`/tv power`: turn it on or off
`/tv volume`: up, down or mute
`/tv app`: open an app, such as Netflix
`/tv key`: press a remote button, such as home, back or play"""


class HelpCog(commands.Cog):
    def __init__(self, bot: HomeBot) -> None:
        self.bot = bot

    @app_commands.command(description="Show what this bot can do")
    async def help(self, interaction: discord.Interaction) -> None:
        config = self.bot.config
        parts = [CHORES]
        if config.ha_enabled:
            parts.append(HOUSE)
            if config.tv_media_player:
                parts.append(TV)
        parts.append(SETTINGS)
        parts.append(f"The daily reminder posts at {config.reminder_time}. "
                     "Only you can see the replies to your commands.")
        await interaction.response.send_message("\n\n".join(parts), ephemeral=True)


async def setup(bot: HomeBot) -> None:
    await bot.add_cog(HelpCog(bot))
