"""Write a small read-only snapshot of the house for a local dashboard."""
from __future__ import annotations

import json
import logging
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from discord.ext import commands, tasks

from ..app import HomeBot
from ..ha_client import HAError

log = logging.getLogger(__name__)

DAYS_AHEAD = 14


class FeedCog(commands.Cog):
    def __init__(self, bot: HomeBot) -> None:
        self.bot = bot
        self.path = Path(bot.config.feed_path)
        self.zone = ZoneInfo(bot.config.timezone)

    async def cog_load(self) -> None:
        self.write.start()

    async def cog_unload(self) -> None:
        self.write.cancel()

    async def snapshot(self) -> dict:
        config = self.bot.config
        now = datetime.now(UTC)
        today = now.astimezone(self.zone).date()
        names = {person.discord_user_id: person.name for person in config.people}
        rows = await self.bot.store.list_due((today + timedelta(days=DAYS_AHEAD)).isoformat())
        feed = {
            "version": 1,
            "updatedAt": now.isoformat(timespec="seconds"),
            "today": today.isoformat(),
            "chores": [
                {
                    "id": row["id"], "title": row["title"], "who": row["assignee"], "due": row["next_due"],
                    "overdue": row["next_due"] < today.isoformat(),
                }
                for row in rows
            ],
            "done": [
                {"title": row["title"], "by": names.get(row["done_by"], "someone"), "at": row["done_at"]}
                for row in await self.bot.store.recent_completions(10)
            ],
            "homeAssistant": "off",
            "devices": [],
            "tv": None,
        }
        if config.ha_enabled:
            await self._add_home(feed)
        return feed

    async def _add_home(self, feed: dict) -> None:
        config = self.bot.config
        player = config.tv_media_player
        wanted = [device.entity_id for device in config.devices] + ([player] if player else [])
        try:
            states = {state["entity_id"]: state for state in await self.bot.ha.get_states(wanted)}
        except HAError:
            feed["homeAssistant"] = "unreachable"
            return
        feed["homeAssistant"] = "ok"
        feed["devices"] = [
            {"name": device.name, "state": states.get(device.entity_id, {}).get("state", "unavailable")}
            for device in config.devices
        ]
        if player:
            state = states.get(player, {})
            attributes = state.get("attributes", {})
            feed["tv"] = {
                "state": state.get("state", "unavailable"),
                "app": attributes.get("source") or attributes.get("app_name"),
            }

    @tasks.loop(seconds=30)
    async def write(self) -> None:
        # Only report "alive" while Discord is connected, so the dashboard can tell when the bot is offline.
        if not self.bot.is_ready():
            return
        try:
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps(await self.snapshot()), encoding="utf-8")
            os.chmod(temporary, 0o644)
            os.replace(temporary, self.path)
        except Exception as error:
            log.warning("Could not write the dashboard feed (%s). Will retry.", type(error).__name__)


async def setup(bot: HomeBot) -> None:
    await bot.add_cog(FeedCog(bot))
