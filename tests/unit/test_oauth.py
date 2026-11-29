"""OAuth's rules that need no database: PKCE, client documents, redirect URIs,
and the connection's name (R3 TDD 5.3 to 5.5)."""

import base64
import hashlib

import pytest
from pydantic import ValidationError

from koach.dtos.oauth import ApproveIn
from koach.services.oauth import pkce_matches
from koach.services.oauth_metadata import (
    ClientMetadata,
    ClientRefusedError,
    redirect_allowed,
    resolve_client,
)

pytestmark = pytest.mark.anyio

CLIENT_ID = "https://claude.example.test/oauth/client.json"
VERIFIER = "synthetic-verifier-" + "v" * 40


def _challenge(verifier: str) -> str:
    hashed = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(hashed).rstrip(b"=").decode()


def test_pkce_s256_matches_only_its_own_verifier():
    challenge = _challenge(VERIFIER)
    assert pkce_matches(VERIFIER, challenge)
    assert not pkce_matches(VERIFIER + "x", challenge)
    # `plain`: the challenge sent back as the verifier is refused.
    assert not pkce_matches(challenge, challenge)
    assert not pkce_matches("short", _challenge("short"))


class Documents:
    def __init__(self, doc: dict) -> None:
        self.doc = doc

    async def fetch(self, url: str) -> dict:
        return self.doc


def _doc(**changes) -> dict:
    return {
        "client_id": CLIENT_ID,
        "client_name": "Claude",
        "redirect_uris": ["https://claude.example.test/api/mcp/auth_callback"],
        **changes,
    }


async def test_a_client_document_names_itself_and_a_public_client():
    client = await resolve_client(Documents(_doc()), CLIENT_ID)
    assert (client.client_name, client.host, client.loopback) == (
        "Claude",
        "claude.example.test",
        False,
    )
    long = await resolve_client(Documents(_doc(client_name="  " + "A" * 90)), CLIENT_ID)
    assert long.client_name == "A" * 60


@pytest.mark.parametrize(
    ("client_id", "doc"),
    [
        ("http://claude.example.test/oauth/client.json", _doc()),
        (
            "https://claude.example.test/",
            _doc(client_id="https://claude.example.test/"),
        ),
        (CLIENT_ID, _doc(client_id="https://other.example.test/client.json")),
        (CLIENT_ID, _doc(redirect_uris=[])),
        (CLIENT_ID, _doc(redirect_uris=["javascript:alert(1)"])),
        (CLIENT_ID, _doc(redirect_uris=["http://claude.example.test/cb"])),
        (CLIENT_ID, _doc(token_endpoint_auth_method="client_secret_post")),
        (CLIENT_ID, _doc(client_name=" ")),
    ],
)
async def test_a_client_that_does_not_check_out_is_refused(client_id, doc):
    with pytest.raises(ClientRefusedError, match="client_not_found"):
        await resolve_client(Documents(doc), client_id)


def test_a_redirect_matches_exactly_or_on_another_loopback_port():
    hosted = ClientMetadata(CLIENT_ID, "Claude", ("https://claude.example.test/cb",))
    assert redirect_allowed(hosted, "https://claude.example.test/cb")
    for other in (
        "https://claude.example.test/cb/evil",
        "https://claude.example.test/cbx",
        "https://claude.example.test/cb?next=evil",
        "https://claude.example.test.evil.test/cb",
        "https://claude.example.test:8443/cb",
    ):
        assert not redirect_allowed(hosted, other), other

    local = ClientMetadata(CLIENT_ID, "Claude Code", ("http://127.0.0.1/callback",))
    assert local.loopback
    assert redirect_allowed(local, "http://127.0.0.1:53682/callback")
    assert not redirect_allowed(local, "http://127.0.0.1:53682/callback/x")
    assert not redirect_allowed(local, "http://localhost:53682/callback")
    assert not redirect_allowed(local, "https://127.0.0.1:53682/callback")


@pytest.mark.parametrize("name", ["Koach", " koach ", "KOACH", "", " ", "A" * 61])
def test_a_connection_name_is_1_to_60_characters_and_not_koach(name):
    with pytest.raises(ValidationError):
        ApproveIn(name=name)


def test_a_connection_name_is_trimmed():
    assert ApproveIn(name="  Claude on my phone ").name == "Claude on my phone"
    assert ApproveIn(name="Koach helper").name == "Koach helper"
