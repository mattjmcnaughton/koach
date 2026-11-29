"""The client metadata fetch: public addresses only, pinned, no redirects, capped.

A fake resolver and an `httpx.MockTransport` stand in for DNS and the network,
so each test sees exactly where the request would connect (R3 TDD 5.3).
"""

import asyncio
import json

import httpx
import pytest

from koach.config import Settings
from koach.services import oauth_metadata
from koach.services.oauth_metadata import ClientRefusedError, HttpMetadataFetcher

pytestmark = pytest.mark.anyio

URL = "https://client.example.test/oauth/metadata.json"
DOC = {
    "client_id": URL,
    "client_name": "Synthetic Claude",
    "redirect_uris": ["https://client.example.test/callback"],
}
PUBLIC = "93.184.215.14"


class Resolver:
    """Answers each lookup with the next address list: a rebinding DNS."""

    def __init__(self, *answers: list[str]) -> None:
        self.answers = list(answers)
        self.calls: list[tuple[str, int]] = []

    async def __call__(self, host: str, port: int) -> list[str]:
        self.calls.append((host, port))
        return self.answers.pop(0)


def _serving(handler) -> tuple[httpx.MockTransport, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    return httpx.MockTransport(record), seen


def _document(_: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json=DOC)


async def test_connects_to_the_checked_address_even_if_dns_changes():
    # Public on the first lookup, loopback on any later one.
    resolver = Resolver([PUBLIC], ["127.0.0.1"])
    transport, seen = _serving(_document)
    assert await HttpMetadataFetcher(resolver, transport).fetch(URL) == DOC
    assert resolver.calls == [("client.example.test", 443)]
    [request] = seen
    assert request.url.host == PUBLIC
    assert request.url.path == "/oauth/metadata.json"
    # TLS checks the real name, and the server sees it as Host.
    assert request.extensions["sni_hostname"] == "client.example.test"
    assert request.headers["host"] == "client.example.test"
    assert request.headers["accept-encoding"] == "identity"


@pytest.mark.parametrize(
    "addresses",
    [
        ["127.0.0.1"],  # loopback
        ["::1"],
        ["10.0.0.5"],  # private
        ["192.168.1.20"],
        ["169.254.169.254"],  # link-local: cloud metadata
        ["100.64.0.1"],  # carrier-grade NAT
        ["224.0.0.1"],  # multicast
        ["240.0.0.1"],  # reserved
        [PUBLIC, "10.0.0.5"],  # one bad answer among good ones
        ["64:ff9b::a00:5"],  # NAT64 to 10.0.0.5
        ["::127.0.0.1"],  # IPv4-compatible loopback
        ["::ffff:10.0.0.5"],  # IPv4-mapped private
        ["2002:a00:5::1"],  # 6to4 wrapping 10.0.0.5
        [],
    ],
)
async def test_a_non_public_answer_is_refused_before_any_request(addresses):
    transport, seen = _serving(_document)
    with pytest.raises(ClientRefusedError, match="client_not_found"):
        await HttpMetadataFetcher(Resolver(addresses), transport).fetch(URL)
    assert seen == []


async def test_a_redirect_is_refused_not_followed():
    def redirect(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/oauth/metadata.json":
            return httpx.Response(302, headers={"Location": "/elsewhere.json"})
        return httpx.Response(200, json=DOC)

    transport, seen = _serving(redirect)
    with pytest.raises(ClientRefusedError):
        await HttpMetadataFetcher(Resolver([PUBLIC]), transport).fetch(URL)
    assert [r.url.path for r in seen] == ["/oauth/metadata.json"]


async def test_a_body_over_5_kb_is_refused():
    padded = {**DOC, "padding": "x" * (5 * 1024)}
    transport, _ = _serving(lambda _: httpx.Response(200, json=padded))
    with pytest.raises(ClientRefusedError):
        await HttpMetadataFetcher(Resolver([PUBLIC]), transport).fetch(URL)
    # Just under the cap is read.
    small = {**DOC, "padding": "x" * 4000}
    transport, _ = _serving(lambda _: httpx.Response(200, json=small))
    assert await HttpMetadataFetcher(Resolver([PUBLIC]), transport).fetch(URL) == small


async def test_a_compressed_body_is_never_expanded():
    import gzip

    # 5 MB of padding that compresses to a few KB.
    packed = gzip.compress(json.dumps({**DOC, "padding": "x" * 5_000_000}).encode())
    assert len(packed) < 5 * 1024 * 2
    transport, _ = _serving(
        lambda _: httpx.Response(
            200, content=packed, headers={"Content-Encoding": "gzip"}
        )
    )
    with pytest.raises(ClientRefusedError):
        await HttpMetadataFetcher(Resolver([PUBLIC]), transport).fetch(URL)


async def test_a_slow_server_is_refused(monkeypatch):
    monkeypatch.setattr(oauth_metadata, "METADATA_TIMEOUT_SECONDS", 0.05)
    never = asyncio.Event()

    class Hanging(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            await never.wait()
            raise AssertionError("unreachable")

    with pytest.raises(ClientRefusedError):
        await HttpMetadataFetcher(Resolver([PUBLIC]), Hanging()).fetch(URL)


async def test_loopback_metadata_needs_the_test_only_setting():
    url = "http://127.0.0.1:9123/client.json"
    doc = {**DOC, "client_id": url}
    transport, seen = _serving(lambda _: httpx.Response(200, json=doc))
    allowed = Settings(_env_file=None, oauth_allow_loopback_metadata=True)
    assert not oauth_metadata.is_client_id_url(url, Settings(_env_file=None))
    assert oauth_metadata.is_client_id_url(url, allowed)
    fetched = await HttpMetadataFetcher(
        Resolver(["127.0.0.1"]), transport, allowed
    ).fetch(url)
    assert fetched == doc
    assert seen[0].url.port == 9123
