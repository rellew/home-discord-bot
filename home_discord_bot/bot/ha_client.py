"""Thin async client for the Home Assistant REST API."""
from __future__ import annotations

from typing import Any

import aiohttp


class HAError(Exception):
    """HA unreachable or returned an error. Message is safe to show users."""


class HAClient:
    def __init__(self, base_url: str, token: str, session: aiohttp.ClientSession) -> None:
        self._base = base_url.rstrip("/") + "/api"
        self._headers = {"Authorization": f"Bearer {token}"}
        self._session = session

    async def get_state(self, entity_id: str) -> dict[str, Any]:
        """GET /api/states/<entity_id>."""
        raise NotImplementedError  # TODO(codex)

    async def get_states(self, entity_ids: list[str]) -> list[dict[str, Any]]:
        """Fetch several states (one GET /api/states, filtered locally)."""
        raise NotImplementedError  # TODO(codex)

    async def call_service(self, domain: str, service: str, data: dict[str, Any]) -> list[dict[str, Any]]:
        """POST /api/services/<domain>/<service>. 10 s timeout; wrap failures in HAError."""
        raise NotImplementedError  # TODO(codex)

    async def ping(self) -> bool:
        """GET /api/ -> True if HA answers."""
        raise NotImplementedError  # TODO(codex)
