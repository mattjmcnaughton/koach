"""OpenRouter's key API (ADR 0007): check a key, and create or delete keys.

Model calls go through `services/models.py` and pydantic-ai instead; this
adapter only reads a key's details and, with the operator's management key,
creates and deletes the keys Koach provisions. It never logs, raises or
returns a key: errors carry fixed codes and messages, and the log has the
operation, status and milliseconds only.
"""

import time
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal

import httpx
import structlog

from koach.errors import AppError

log = structlog.get_logger(__name__)

API_URL = "https://openrouter.ai/api/v1"
Reset = Literal["daily", "weekly", "monthly"]


class ModelKeyError(AppError):
    """A refused or failed key operation; the message is safe to show."""

    def __init__(self, code: str, message: str, status_code: int) -> None:
        super().__init__(message)
        self.code = code
        self.status_code = status_code


def unavailable(message: str = "OpenRouter could not be reached.") -> ModelKeyError:
    return ModelKeyError("model_key_unavailable", message, 502)


def unreadable() -> ModelKeyError:
    return unavailable("OpenRouter sent a reply Koach can't read.")


@dataclass(frozen=True)
class CreatedKey:
    """A new key, shown once by OpenRouter, and the hash that deletes it."""

    key: str
    hash: str


class OpenRouterKeys:
    """OpenRouter's `/key` and `/keys` endpoints; tests pass a fake transport."""

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.transport = transport

    async def _call(
        self,
        operation: str,
        method: str,
        path: str,
        key: str,
        body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        started = time.monotonic()
        try:
            async with httpx.AsyncClient(
                # Short: provisioning runs inside a sign-in.
                transport=self.transport,
                timeout=10,
                follow_redirects=False,
            ) as client:
                response = await client.request(
                    method,
                    API_URL + path,
                    json=body,
                    headers={"Authorization": f"Bearer {key}"},
                )
        except httpx.HTTPError:
            log.warning("openrouter_request_failed", operation=operation)
            raise unavailable() from None
        except (UnicodeError, httpx.InvalidURL):
            # A key or hash httpx cannot put in a header or path: never sent.
            raise ModelKeyError(
                "model_key_invalid", "That isn't an OpenRouter key.", 422
            ) from None
        log.info(
            "openrouter_request",
            operation=operation,
            status=response.status_code,
            ms=round((time.monotonic() - started) * 1000),
        )
        if response.status_code in (401, 403):
            raise ModelKeyError(
                "model_key_rejected", "OpenRouter didn't accept this key.", 422
            )
        # Deleting a key that is already gone is done.
        if response.status_code == 404 and method == "DELETE":
            return {}
        if response.status_code not in (200, 201):
            raise unavailable("OpenRouter returned an error. Try again.")
        try:
            payload = response.json()
        except ValueError:
            raise unreadable() from None
        if not isinstance(payload, dict):
            raise unreadable()
        return payload

    async def check(self, key: str) -> None:
        """Prove `key` works for inference (`GET /key`); refuse a management key."""
        data = (await self._call("key_check", "GET", "/key", key)).get("data")
        if not isinstance(data, dict):
            raise unreadable()
        if data.get("is_management_key") or data.get("is_provisioning_key"):
            raise ModelKeyError(
                "model_key_rejected",
                "That's a management key. Paste an ordinary OpenRouter key.",
                422,
            )

    async def create(
        self, management_key: str, name: str, limit_usd: Decimal, reset: Reset | None
    ) -> CreatedKey:
        """A new key that may spend `limit_usd` per `reset` period (or in all)."""
        payload = await self._call(
            "key_create",
            "POST",
            "/keys",
            management_key,
            {"name": name, "limit": float(limit_usd), "limit_reset": reset},
        )
        try:
            return CreatedKey(key=payload["key"], hash=payload["data"]["hash"])
        except (KeyError, TypeError):
            raise unreadable() from None

    async def delete(self, management_key: str, key_hash: str) -> None:
        await self._call("key_delete", "DELETE", f"/keys/{key_hash}", management_key)
