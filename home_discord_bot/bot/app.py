"""Bot class: wires config, HA client, store, cogs, and the permission check."""
from __future__ import annotations

import logging

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

from .config import Config
from .ha_client import HAClient
from .store import ChoreStore

log = logging.getLogger(__name__)

COGS = ("bot.cogs.devices", "bot.cogs.tv", "bot.cogs.chores", "bot.cogs.status")


def is_allowed(user_id: int, config: Config) -> bool:
    """Rule 1 in SPEC.md. Keep pure so it is easy to test."""
    return user_id in config.allowed_user_ids


class HomeBot(commands.Bot):
    def __init__(self, config: Config) -> None:
        intents = discord.Intents.default()   # no privileged intents needed
        super().__init__(command_prefix=commands.when_mentioned, intents=intents)
        self.config = config
        self.ha: HAClient | None = None
        self.store = ChoreStore(config.db_path)
        self.tree.interaction_check = self._check  # type: ignore[method-assign]

    async def _check(self, interaction: discord.Interaction) -> bool:
        if is_allowed(interaction.user.id, self.config):
            return True
        await interaction.response.send_message("Sorry, you're not allowed to use this bot.", ephemeral=True)
        return False

    async def setup_hook(self) -> None:
        self.http_session = aiohttp.ClientSession()
        self.ha = HAClient(self.config.ha_url, self.config.ha_token, self.http_session)
        await self.store.init()
        for cog in COGS:
            await self.load_extension(cog)
        guild = discord.Object(id=self.config.guild_id)
        self.tree.copy_global_to(guild=guild)
        await self.tree.sync(guild=guild)
        log.info("Slash commands synced to guild %s", self.config.guild_id)

    async def close(self) -> None:
        await super().close()
        if getattr(self, "http_session", None):
            await self.http_session.close()

    async def on_app_command_error(self, interaction: discord.Interaction, error: app_commands.AppCommandError) -> None:
        # TODO(codex): register on self.tree.error; map HAError to a friendly ephemeral message; log others.
        raise NotImplementedError
