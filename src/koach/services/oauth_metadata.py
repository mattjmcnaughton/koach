"""Client identity for OAuth: Client ID Metadata Documents (R3 TDD 5.3, ADR 0011).

Ported from aleph's `HttpMetadataFetcher`. A `client_id` is an HTTPS URL with
a path; Koach fetches the document it names for each authorize request and
stores nothing per client. Koach makes this request to a URL anyone chooses,
so the fetch is a security boundary:

- the host is resolved once, every address must be public (not loopback,
  private, link-local, carrier-grade NAT, multicast or reserved), and the
  request connects to that checked address while TLS verifies the real
  hostname, so DNS rebinding cannot reach an internal address;
- no redirects, a 5 KB cap and 5 seconds in all;
- the document must be a JSON object whose `client_id` is the URL, with a
  `client_name`, a non-empty `redirect_uris` list, and
  `token_endpoint_auth_method` absent or `none`.

Redirect URIs must be `https`, or `http` on a loopback host, so the consent
page never sends the browser to a `javascript:` or `data:` URI. A requested
redirect must match a listed one exactly, except that a loopback one may use
any port (RFC 8252 7.3), which is how Claude Code and Amp's CLI receive the
code. The client's name is untrusted text, cut to 60 characters.

Tests and local development inject a fetcher that serves fixed documents.
`oauth_allow_loopback_metadata` lets T62's end-to-end test serve one over
http from loopback; production refuses to start with it.
"""

import asyncio
import ipaddress
import json
import socket
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import urlsplit

import httpx

from koach.config import Settings, settings

MAX_METADATA_BYTES = 5 * 1024
METADATA_TIMEOUT_SECONDS = 5.0
NAME_LENGTH = 60
_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


class ClientRefusedError(Exception):
    """The client or its document does not check out; never sent to the client.

    `code` is the `/connect/error` page's: `client_not_found` for a document
    that cannot be fetched or is not a client's, `redirect_not_listed`.
    """

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class ClientMetadata:
    client_id: str
    client_name: str
    redirect_uris: tuple[str, ...]

    @property
    def host(self) -> str:
        """The host that published the document, shown on the consent page."""
        return urlsplit(self.client_id).netloc

    @property
    def loopback(self) -> bool:
        """Every redirect URI is loopback: the app runs on a computer, and any
        local program could claim its name (Q13 default, awaiting Matt)."""
        return all(is_loopback(uri) for uri in self.redirect_uris)


class MetadataFetcher(Protocol):
    """Fetches a client's metadata document; raises `ClientRefusedError`."""

    async def fetch(self, url: str) -> Mapping[str, Any]: ...


def is_loopback(uri: str) -> bool:
    parts = urlsplit(uri)
    return parts.scheme == "http" and parts.hostname in _LOOPBACK_HOSTS


def is_client_id_url(client_id: str, config: Settings = settings) -> bool:
    """An HTTPS URL with a path, no fragment and no credentials."""
    parts = urlsplit(client_id)
    scheme_ok = parts.scheme == "https" or (
        config.oauth_allow_loopback_metadata and is_loopback(client_id)
    )
    return (
        scheme_ok
        and bool(parts.hostname)
        and parts.path not in ("", "/")
        and not parts.fragment
        and parts.username is None
        and parts.password is None
    )


def _redirect_uri_ok(uri: str) -> bool:
    parts = urlsplit(uri)
    return (
        (parts.scheme == "https" or is_loopback(uri))
        and bool(parts.hostname)
        and not parts.fragment
        and parts.username is None
        and parts.password is None
    )


async def resolve_client(
    fetcher: MetadataFetcher, client_id: str, config: Settings = settings
) -> ClientMetadata:
    """The client a `client_id` URL names, its document checked."""
    if not is_client_id_url(client_id, config):
        raise ClientRefusedError("client_not_found")
    doc = await fetcher.fetch(client_id)
    if doc.get("client_id") != client_id:
        raise ClientRefusedError("client_not_found")
    uris = doc.get("redirect_uris")
    if (
        not isinstance(uris, list)
        or not uris
        or not all(isinstance(uri, str) and _redirect_uri_ok(uri) for uri in uris)
    ):
        raise ClientRefusedError("client_not_found")
    # A public client: no secrets, only PKCE.
    if doc.get("token_endpoint_auth_method", "none") != "none":
        raise ClientRefusedError("client_not_found")
    name = doc.get("client_name")
    if not isinstance(name, str) or not name.strip():
        raise ClientRefusedError("client_not_found")
    return ClientMetadata(
        client_id=client_id,
        client_name=name.strip()[:NAME_LENGTH],
        redirect_uris=tuple(uris),
    )


def redirect_allowed(client: ClientMetadata, redirect_uri: str) -> bool:
    """Exactly one listed, or a listed loopback URI on another port."""
    if redirect_uri in client.redirect_uris:
        return True
    if not is_loopback(redirect_uri):
        return False
    asked = urlsplit(redirect_uri)
    return any(
        is_loopback(uri)
        and (parts := urlsplit(uri)).hostname == asked.hostname
        and parts.path == asked.path
        and parts.query == asked.query
        and not asked.fragment
        for uri in client.redirect_uris
    )


Resolver = Callable[[str, int], Awaitable[list[str]]]


async def _resolve(host: str, port: int) -> list[str]:
    infos = await asyncio.get_running_loop().getaddrinfo(
        host, port, type=socket.SOCK_STREAM
    )
    return [str(info[4][0]) for info in infos]


# IPv6 forms that carry an IPv4 address a gateway may translate to: NAT64 and
# the deprecated IPv4-compatible range, which `is_global` calls global.
_TRANSLATED = (
    ipaddress.ip_network("64:ff9b::/96"),
    ipaddress.ip_network("64:ff9b:1::/48"),
    ipaddress.ip_network("::/96"),
)


def _public(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    # `is_global` is false for loopback, private, link-local, carrier-grade
    # NAT and reserved ranges; multicast can be global, so refuse it too.
    if ip.version == 6 and (
        ip.ipv4_mapped or ip.sixtofour or ip.teredo or any(ip in n for n in _TRANSLATED)
    ):
        return False
    return ip.is_global and not ip.is_multicast


class HttpMetadataFetcher:
    """Fetches metadata over HTTPS from public addresses only (SSRF guard)."""

    def __init__(
        self,
        resolve: Resolver = _resolve,
        transport: httpx.AsyncBaseTransport | None = None,
        config: Settings = settings,
    ) -> None:
        self._resolve = resolve
        self._transport = transport
        self._config = config

    async def fetch(self, url: str) -> Mapping[str, Any]:
        try:
            async with asyncio.timeout(METADATA_TIMEOUT_SECONDS):
                return await self._fetch(url)
        except TimeoutError:
            raise ClientRefusedError("client_not_found") from None

    async def _fetch(self, url: str) -> Mapping[str, Any]:
        parts = urlsplit(url)
        host = parts.hostname or ""
        loopback = self._config.oauth_allow_loopback_metadata and is_loopback(url)
        port = parts.port or (80 if loopback else 443)
        try:
            addresses = await self._resolve(host, port)
        except OSError:
            raise ClientRefusedError("client_not_found") from None
        if not addresses or not (
            loopback or all(_public(address) for address in addresses)
        ):
            raise ClientRefusedError("client_not_found")
        pinned = ipaddress.ip_address(addresses[0])
        netloc = f"[{pinned}]" if pinned.version == 6 else str(pinned)
        target = parts._replace(netloc=f"{netloc}:{port}").geturl()
        try:
            async with (
                httpx.AsyncClient(
                    timeout=METADATA_TIMEOUT_SECONDS,
                    follow_redirects=False,
                    transport=self._transport,
                ) as client,
                client.stream(
                    "GET",
                    target,
                    headers={
                        "Accept": "application/json",
                        # The cap counts bytes as sent: no compressed bodies.
                        "Accept-Encoding": "identity",
                        "Host": parts.netloc.rsplit("@", 1)[-1],
                    },
                    extensions={"sni_hostname": host},
                ) as response,
            ):
                # A redirect is refused like any other non-200 answer, and a
                # compressed body too: the cap counts bytes as sent.
                encoding = response.headers.get("content-encoding", "identity")
                if response.status_code != 200 or encoding.lower() != "identity":
                    raise ClientRefusedError("client_not_found")
                body = b""
                async for chunk in response.aiter_bytes():
                    body += chunk
                    if len(body) > MAX_METADATA_BYTES:
                        raise ClientRefusedError("client_not_found")
            doc = json.loads(body)
        except (httpx.HTTPError, ValueError):
            raise ClientRefusedError("client_not_found") from None
        if not isinstance(doc, dict):
            raise ClientRefusedError("client_not_found")
        return doc


def get_metadata_fetcher() -> MetadataFetcher:
    """FastAPI dependency; tests replace it with a fetcher of fixed documents."""
    return HttpMetadataFetcher()
