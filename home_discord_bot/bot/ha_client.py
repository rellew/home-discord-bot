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

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            async with self._session.request(
                method, self._base + path, headers=self._headers, timeout=aiohttp.ClientTimeout(total=10),
                allow_redirects=False, **kwargs,
            ) as response:
                if not 200 <= response.status < 300:
                    raise HAError(f"Home Assistant returned HTTP {response.status}.")
                return await response.json()
        except TimeoutError:
            raise HAError("Home Assistant took too long to respond.") from None
        except (aiohttp.ClientError, OSError, ValueError):
            raise HAError("Could not reach Home Assistant or read its response.") from None

    async def get_state(self, entity_id: str) -> dict[str, Any]:
        return await self._request("GET", f"/states/{entity_id}")

    async def get_states(self, entity_ids: list[str]) -> list[dict[str, Any]]:
        wanted = set(entity_ids)
        return [state for state in await self._request("GET", "/states") if state["entity_id"] in wanted]

    async def call_service(self, domain: str, service: str, data: dict[str, Any]) -> list[dict[str, Any]]:
        return await self._request("POST", f"/services/{domain}/{service}", json=data)

    async def ping(self) -> bool:
        try:
            await self._request("GET", "/")
        except HAError:
            return False
        return True
