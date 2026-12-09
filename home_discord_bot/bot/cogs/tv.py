"""Control the Roku through Home Assistant."""
from __future__ import annotations

from typing import Literal

import discord
from discord import app_commands
from discord.ext import commands

from ..app import HomeBot, UserError


class TvCog(commands.GroupCog, group_name="tv", group_description="Control the Roku TV"):
    def __init__(self, bot: HomeBot) -> None:
        self.bot = bot

    def _player(self) -> str:
        player = self.bot.config.tv_media_player
        if not player:
            raise UserError("Set tv_media_player in the bot options first.")
        return player

    async def _confirm(self, interaction: discord.Interaction, player: str) -> None:
        state = await self.bot.ha.get_state(player)
        attributes = state["attributes"]
        parts = [f"TV state: **{state['state']}**"]
        if source := attributes.get("source") or attributes.get("app_name"):
            parts.append(f"app: **{source}**")
        if attributes.get("is_volume_muted"):
            parts.append("muted")
        if (volume := attributes.get("volume_level")) is not None:
            parts.append(f"volume: **{volume:.0%}**")
        await interaction.followup.send(", ".join(parts), ephemeral=True)

    @app_commands.command(description="Toggle TV power")
    async def power(self, interaction: discord.Interaction) -> None:
        player = self._player()
        await interaction.response.defer(ephemeral=True, thinking=True)
        await self.bot.ha.call_service("media_player", "toggle", {"entity_id": player})
        await self._confirm(interaction, player)

    @app_commands.command(description="Change TV volume")
    async def volume(self, interaction: discord.Interaction, action: Literal["up", "down", "mute"]) -> None:
        player = self._player()
        await interaction.response.defer(ephemeral=True, thinking=True)
        data = {"entity_id": player}
        if action == "mute":
            state = await self.bot.ha.get_state(player)
            data["is_volume_muted"] = not state["attributes"].get("is_volume_muted", False)
        await self.bot.ha.call_service("media_player", f"volume_{action}", data)
        await self._confirm(interaction, player)

    @app_commands.command(description="Open a Roku app by its Home Assistant source name")
    async def app(self, interaction: discord.Interaction, name: str) -> None:
        player = self._player()
        await interaction.response.defer(ephemeral=True, thinking=True)
        await self.bot.ha.call_service("media_player", "select_source", {"entity_id": player, "source": name})
        await self._confirm(interaction, player)

    @app_commands.command(description="Send a Roku remote key such as home, back, or play")
    async def key(self, interaction: discord.Interaction, name: str) -> None:
        player = self._player()
        remote = self.bot.config.tv_remote
        if not remote:
            raise UserError("Set tv_remote in the bot options first.")
        await interaction.response.defer(ephemeral=True, thinking=True)
        await self.bot.ha.call_service("remote", "send_command", {"entity_id": remote, "command": name.strip().lower()})
        await self._confirm(interaction, player)


async def setup(bot: HomeBot) -> None:
    await bot.add_cog(TvCog(bot))
