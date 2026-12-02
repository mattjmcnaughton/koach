"""The Web Push sender: VAPID-signed, encrypted, one try (T79, ported from Aleph).

`WebPushSender` encrypts a message to one device (domain/push.py), signs a
VAPID token for the push service, and posts it with `httpx`. It never
follows a redirect or retries: a reminder is sent at most once.

- 201 is `delivered`: the push service accepted it, which is not proof the
  phone showed it.
- 404 or 410 is `gone`: the browser dropped the subscription, so the caller
  deletes the device.
- Anything else, a network error or a stored endpoint off the allowlist, is
  `error`.

Without `VAPID_PRIVATE_KEY` the sender is `NullPushSender`, which sends
nothing and answers `disabled`. Tests use a recording fake instead.

Endpoints are capabilities: they never reach a log or span (constitution 5.4,
8.2). HTTPX's own request log line has its URL redacted below.
"""

import contextlib
import hashlib
import json
import logging
import time
from collections.abc import Callable
from enum import StrEnum
from functools import lru_cache
from typing import Protocol
from urllib.parse import urlsplit

import httpx
from cryptography.hazmat.primitives import serialization
from joserfc import jwt
from joserfc.jwk import ECKey

from koach.config import settings
from koach.domain.push import (
    encode_key,
    encrypt_payload,
    is_allowed_endpoint,
    load_private_key,
    public_bytes,
    subscription_keys,
)
from koach.domain.reminders import TTL, PushMessage
from koach.models.reminders import PushDevice


class _RedactPushURL(logging.Filter):
    """HTTPX logs each request's URL; a push endpoint's is redacted."""

    def filter(self, record: logging.LogRecord) -> bool:
        if (
            record.msg == 'HTTP Request: %s %s "%s %d %s"'
            and isinstance(record.args, tuple)
            and len(record.args) == 5
            and is_allowed_endpoint(str(record.args[1]))
        ):
            record.args = (record.args[0], "[push endpoint]", *record.args[2:])
        return True


logging.getLogger("httpx").addFilter(_RedactPushURL())


class PushResult(StrEnum):
    DELIVERED = "delivered"
    GONE = "gone"
    ERROR = "error"
    DISABLED = "disabled"


class PushSender(Protocol):
    # The key browsers subscribe with; None when nothing is sent.
    public_key: str | None

    async def send(self, device: PushDevice, message: PushMessage) -> PushResult: ...


class NullPushSender:
    """No VAPID key: nothing is sent."""

    public_key: str | None = None

    async def send(self, device: PushDevice, message: PushMessage) -> PushResult:
        return PushResult.DISABLED


class WebPushSender:
    public_key: str | None

    def __init__(
        self,
        private_key: str,
        origin: str,
        *,
        client: httpx.AsyncClient | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        key = load_private_key(private_key)
        self.public_key = encode_key(public_bytes(key.public_key()))
        self._jwt_key = ECKey.import_key(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        self._origin = origin
        self._client = client
        self._clock = clock
        self._tokens: dict[str, tuple[int, str]] = {}

    def _token(self, audience: str) -> str:
        """A VAPID JWT for one push service, kept until an hour before expiry."""
        now = int(self._clock())
        cached = self._tokens.get(audience)
        if cached is not None and cached[0] - now > 3600:
            return cached[1]
        expiry = now + 12 * 3600
        token = jwt.encode(
            {"alg": "ES256", "typ": "JWT"},
            {"aud": audience, "sub": self._origin, "exp": expiry},
            self._jwt_key,
        )
        self._tokens[audience] = expiry, token
        return token

    async def _post(
        self, url: str, body: bytes, headers: dict[str, str]
    ) -> httpx.Response:
        async with contextlib.AsyncExitStack() as stack:
            client = self._client or await stack.enter_async_context(
                httpx.AsyncClient(trust_env=False)
            )
            return await client.post(
                url, content=body, headers=headers, follow_redirects=False, timeout=10
            )
        raise AssertionError("unreachable")

    async def send(self, device: PushDevice, message: PushMessage) -> PushResult:
        # Stored data is checked again before any crypto or network.
        if not is_allowed_endpoint(device.endpoint):
            return PushResult.ERROR
        try:
            public, auth = subscription_keys(device.p256dh, device.auth)
            payload = json.dumps(
                message.payload(self._origin), ensure_ascii=False, separators=(",", ":")
            ).encode()
            audience = f"https://{urlsplit(device.endpoint).hostname}"
            topic = hashlib.sha256(message.tag.encode()).digest()[:24]
            response = await self._post(
                device.endpoint,
                encrypt_payload(payload, public, auth),
                {
                    "Authorization": (
                        f"vapid t={self._token(audience)}, k={self.public_key}"
                    ),
                    "Content-Encoding": "aes128gcm",
                    "Content-Type": "application/octet-stream",
                    "TTL": str(TTL),
                    "Urgency": "normal",
                    # A later reminder of the same kind and day replaces this one.
                    "Topic": encode_key(topic),
                },
            )
        except (ValueError, httpx.HTTPError):
            # Never logged: an HTTP error's text holds the endpoint.
            return PushResult.ERROR
        if response.status_code == 201:
            return PushResult.DELIVERED
        if response.status_code in (404, 410):
            return PushResult.GONE
        return PushResult.ERROR


@lru_cache(maxsize=1)
def _configured(private_key: str, origin: str) -> PushSender:
    return WebPushSender(private_key, origin) if private_key else NullPushSender()


def configured_sender() -> PushSender:
    """The sender `VAPID_PRIVATE_KEY` makes; `NullPushSender` without one."""
    return _configured(
        settings.vapid_private_key.get_secret_value(), settings.public_origin
    )


def public_key() -> str | None:
    """The key browsers subscribe with, or None when push is off."""
    return configured_sender().public_key
