"""Switch configured Home Assistant entities and confirm their state."""
from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from ..app import HomeBot, UserError


class DevicesCog(commands.Cog):
    def __init__(self, bot: HomeBot) -> None:
        self.bot = bot

    async def _switch(self, interaction: discord.Interaction, device: str, service: str) -> None:
        alias = self.bot.config.device(device)
        if alias is None:
            raise UserError("Choose a configured device.")
        await interaction.response.defer(ephemeral=True, thinking=True)
        await self.bot.ha.call_service("homeassistant", service, {"entity_id": alias.entity_id})
        state = await self.bot.ha.get_state(alias.entity_id)
        await interaction.followup.send(f"{alias.name} is **{state['state']}**.", ephemeral=True)

    async def _devices(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        if not self.bot.allows(interaction):
            return []
        return [
            app_commands.Choice(name=device.name, value=device.name)
            for device in self.bot.config.devices
            if current.strip().casefold() in device.name.casefold()
        ][:25]

    @app_commands.command(name="on", description="Turn on a device")
    @app_commands.autocomplete(device=_devices)
    async def on(self, interaction: discord.Interaction, device: str) -> None:
        await self._switch(interaction, device, "turn_on")

    @app_commands.command(name="off", description="Turn off a device")
    @app_commands.autocomplete(device=_devices)
    async def off(self, interaction: discord.Interaction, device: str) -> None:
        await self._switch(interaction, device, "turn_off")

    @app_commands.command(description="Toggle a device")
    @app_commands.autocomplete(device=_devices)
    async def toggle(self, interaction: discord.Interaction, device: str) -> None:
        await self._switch(interaction, device, "toggle")


async def setup(bot: HomeBot) -> None:
    await bot.add_cog(DevicesCog(bot))
