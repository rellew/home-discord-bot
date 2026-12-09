"""Show configured device states and Home Assistant uptime."""
from __future__ import annotations

from datetime import datetime

import discord
from discord import app_commands
from discord.ext import commands

from ..app import HomeBot


class StatusCog(commands.Cog):
    def __init__(self, bot: HomeBot) -> None:
        self.bot = bot

    @app_commands.command(description="Show device states and Home Assistant uptime")
    async def home(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        config = self.bot.config
        entity_ids = [device.entity_id for device in config.devices]
        player = config.tv_media_player
        if player:
            entity_ids.append(player)
        states = {state["entity_id"]: state for state in await self.bot.ha.get_states([*entity_ids, "sensor.uptime"])}
        uptime = "unavailable (enable the Uptime integration)"
        raw_uptime = states.get("sensor.uptime", {}).get("state")
        if raw_uptime:
            try:
                started = datetime.fromisoformat(raw_uptime)
                if started.tzinfo is not None:
                    uptime = f"running since {discord.utils.format_dt(started, 'R')}"
            except ValueError:
                pass

        lines = [f"Home Assistant uptime: {uptime}"]
        for device in config.devices:
            state = states.get(device.entity_id, {}).get("state", "unavailable")
            lines.append(f"**{discord.utils.escape_markdown(device.name)}**: {state}")

        if player:
            state = states.get(player, {})
            attrs = state.get("attributes", {})
            source = attrs.get("source") or attrs.get("app_name") or "none"
            lines.append(f"**TV**: {state.get('state', 'unavailable')} · {source}")

        description = ""
        for line in lines:
            if description and len(description) + len(line) + 1 > 4000:
                await interaction.followup.send(
                    embed=discord.Embed(title="Home", description=description), ephemeral=True,
                )
                description = ""
            description += line[:3999] + "\n"
        await interaction.followup.send(embed=discord.Embed(title="Home", description=description), ephemeral=True)


async def setup(bot: HomeBot) -> None:
    await bot.add_cog(StatusCog(bot))
