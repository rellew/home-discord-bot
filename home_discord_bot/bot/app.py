"""Wire the Discord bot, Home Assistant client, and persistent store."""
from __future__ import annotations

import logging
from dataclasses import asdict, replace

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

from .config import Config, read_settings, write_settings
from .ha_client import HAClient, HAError
from .store import ChoreStore

log = logging.getLogger(__name__)

CORE_COGS = ("bot.house", "bot.cogs.chores", "bot.cogs.help")
HA_COGS = ("bot.cogs.devices", "bot.cogs.status")
TV_COG = "bot.cogs.tv"
FEED_COG = "bot.cogs.feed"


def cogs_for(config: Config) -> list[str]:
    """Offer only the commands this installation can carry out."""
    cogs = [*CORE_COGS]
    if config.ha_enabled:
        cogs.extend(HA_COGS)
        if config.tv_media_player:
            cogs.append(TV_COG)
    if config.feed_path:
        cogs.append(FEED_COG)
    return cogs


class UserError(Exception):
    """An actionable error message safe to show to the invoking user."""


def is_allowed(user_id: int, config: Config) -> bool:
    return user_id in config.allowed_user_ids


class HomeBot(commands.Bot):
    def __init__(self, config: Config) -> None:
        super().__init__(
            command_prefix=commands.when_mentioned,
            intents=discord.Intents(guilds=True),
            allowed_mentions=discord.AllowedMentions.none(),
        )
        self.config = config
        self.ha: HAClient
        self.http_session: aiohttp.ClientSession | None = None
        self.store = ChoreStore(config.db_path)
        self.tree.interaction_check = self.check_access
        self.tree.error(self.on_app_command_error)

    def allows(self, interaction: discord.Interaction) -> bool:
        return interaction.guild_id == self.config.guild_id and is_allowed(interaction.user.id, self.config)

    async def check_access(self, interaction: discord.Interaction) -> bool:
        if self.allows(interaction):
            return True
        if interaction.type is discord.InteractionType.autocomplete:
            await interaction.response.autocomplete([])
        else:
            await interaction.response.send_message(
                "Only people who live here can use this bot. Someone who does can add you with /household add.",
                ephemeral=True,
            )
        return False

    async def setup_hook(self) -> None:
        self.http_session = aiohttp.ClientSession()
        self.ha = HAClient(self.config.ha_url, self.config.ha_token, self.http_session)
        await self.store.init()
        for cog in cogs_for(self.config):
            await self.load_extension(cog)
        if self.config.guild_id is not None:
            await self.sync_commands()

    async def sync_commands(self) -> None:
        guild = discord.Object(id=self.config.guild_id)
        self.tree.copy_global_to(guild=guild)
        self.tree.clear_commands(guild=None)
        await self.tree.sync(guild=guild)
        log.info("Slash commands synced to guild %s", self.config.guild_id)

    def remember(self, **changes) -> None:
        """Change settings now and keep them across restarts. The household decides who is allowed."""
        if "people" in changes:
            changes["people"] = tuple(changes["people"])
            changes["allowed_user_ids"] = frozenset(person.discord_user_id for person in changes["people"])
        settings = read_settings(self.config.db_path)
        for key, value in changes.items():
            if key == "people":
                value = [asdict(person) for person in value]
            elif key == "allowed_user_ids":
                value = sorted(value)
            settings[key] = value
        write_settings(self.config.db_path, settings)
        self.config = replace(self.config, **changes)

    async def close(self) -> None:
        try:
            await super().close()
        finally:
            if self.http_session is not None:
                await self.http_session.close()

    async def on_app_command_error(self, interaction: discord.Interaction, error: app_commands.AppCommandError) -> None:
        original = error.original if isinstance(error, app_commands.CommandInvokeError) else error
        await self.reply_error(interaction, original)

    async def reply_error(self, interaction: discord.Interaction, error: Exception) -> None:
        if isinstance(error, (HAError, UserError)):
            message = str(error)
        else:
            log.error("Interaction failed (%s)", type(error).__name__)
            message = "Something went wrong while processing that request."
        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=True)
        else:
            await interaction.response.send_message(message, ephemeral=True)
