"""Web Push against independent expectations (T79, ported from Aleph).

RFC 8291 Appendix A's published ciphertext, a VAPID signature checked with a
separate primitive, the endpoint allowlist, and the reminder rules and copy.
"""

import json
import logging
import re
from datetime import datetime, time
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx
import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from koach.config import Settings
from koach.domain.push import (
    decode_key,
    encode_key,
    encrypt_payload,
    is_allowed_endpoint,
    new_private_key,
    public_key_of,
)
from koach.domain.reminders import (
    OpenWorkout,
    due,
    logging_message,
    workout_message,
)
from koach.models.reminders import PushDevice
from koach.services.push import NullPushSender, PushResult, WebPushSender

pytestmark = pytest.mark.anyio

PRIVATE = "yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"
RECEIVER = (
    "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcx"
    "aOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
)
AUTH = "BTBZMqHH6r4Tts7J_aSIgg"
ORIGIN = "https://koach.example.test"
NY = ZoneInfo("America/New_York")


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _device(endpoint: str = "https://web.push.apple.com/subscription") -> PushDevice:
    return PushDevice(
        id=uuid4(), user_id=uuid4(), endpoint=endpoint, p256dh=RECEIVER, auth=AUTH
    )


def _message():
    message = workout_message("2026-11-30", [OpenWorkout("Upper A")])
    assert message is not None
    return message


@pytest.mark.parametrize(
    "host",
    [
        "web.push.apple.com",
        "fcm.googleapis.com",
        "updates.push.services.mozilla.com",
        "wns2-par02p.notify.windows.com",
    ],
)
def test_push_services_are_allowed(host):
    assert is_allowed_endpoint(f"https://{host}/subscription")


@pytest.mark.parametrize(
    "url",
    [
        "http://web.push.apple.com/x",
        "https://evilpush.apple.com/x",
        "https://fcm.googleapis.com.evil.example/x",
        "https://web.push.apple.com:443/x",
        # Credentials in the URL (split so it reads as no email address).
        "https://user" + "@web.push.apple.com/x",
        "https://127.0.0.1/x",
        "https://[::1]/x",
        "https://web.push.apple.com./x",
        "https://web.push.apple.com/x#fragment",
        "https://web.push.apple.com\\@evil.example/x",
        " https://web.push.apple.com/x",
        "https://web.push.apple.com",
    ],
)
def test_anything_else_is_refused(url):
    assert not is_allowed_endpoint(url)


def test_rfc8291_appendix_a():
    # The RFC's own inputs and ciphertext, not a round trip through our code.
    sender = ec.derive_private_key(
        int.from_bytes(decode_key("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw")),
        ec.SECP256R1(),
    )
    encrypted = encrypt_payload(
        b"When I grow up, I want to be a watermelon",
        decode_key(RECEIVER),
        decode_key(AUTH),
        private_key=sender,
        salt=decode_key("DGv6ra1nlYgDCS1FRnbzlw"),
    )
    assert encrypted == decode_key(
        "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6"
        "e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3o"
        "ZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN"
    )


@pytest.mark.parametrize(
    ("status", "result"),
    [
        (201, PushResult.DELIVERED),
        (404, PushResult.GONE),
        (410, PushResult.GONE),
        (200, PushResult.ERROR),
        (307, PushResult.ERROR),
        (413, PushResult.ERROR),
        (429, PushResult.ERROR),
        (500, PushResult.ERROR),
    ],
)
async def test_one_signed_encrypted_post_and_its_answer(status, result):
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(status, headers={"Location": "http://127.0.0.1/x"})

    transport = httpx.MockTransport(respond)
    async with httpx.AsyncClient(transport=transport, follow_redirects=True) as client:
        sender = WebPushSender(PRIVATE, ORIGIN, client=client, clock=lambda: 1000)
        assert await sender.send(_device(), _message()) == result
    # No redirect followed and no retry, even for 429 or 500.
    assert len(requests) == 1
    request = requests[0]
    assert request.headers["TTL"] == "7200"
    assert request.headers["Content-Encoding"] == "aes128gcm"
    assert re.fullmatch(r"[A-Za-z0-9_-]{32}", request.headers["Topic"])
    token, key = request.headers["Authorization"].removeprefix("vapid t=").split(", k=")
    header, claims, signature = token.split(".")
    assert json.loads(decode_key(header))["alg"] == "ES256"
    assert json.loads(decode_key(claims)) == {
        "aud": "https://web.push.apple.com",
        "sub": ORIGIN,
        "exp": 1000 + 12 * 3600,
    }
    # Checked with cryptography's own ECDSA, not the JWT library that signed it.
    raw = decode_key(signature)
    ec.EllipticCurvePublicKey.from_encoded_point(
        ec.SECP256R1(), decode_key(key)
    ).verify(
        encode_dss_signature(int.from_bytes(raw[:32]), int.from_bytes(raw[32:])),
        f"{header}.{claims}".encode(),
        ec.ECDSA(hashes.SHA256()),
    )
    # One aes128gcm record, rs 4096, with a fresh ephemeral key, not VAPID's.
    assert request.content[16:21] == b"\0\0\x10\0\x41"
    assert request.content[21:86] != decode_key(key)


async def test_a_bad_stored_device_or_no_key_never_reaches_the_network():
    def refuse(request):
        pytest.fail("network attempted")

    async with httpx.AsyncClient(transport=httpx.MockTransport(refuse)) as client:
        sender = WebPushSender(PRIVATE, ORIGIN, client=client)
        for url in ("https://evilpush.apple.com/x", "http://web.push.apple.com/x"):
            assert await sender.send(_device(url), _message()) == PushResult.ERROR
        broken = _device()
        broken.p256dh = encode_key(b"\x04" + b"\0" * 64)
        assert await sender.send(broken, _message()) == PushResult.ERROR
    assert await NullPushSender().send(_device(), _message()) == PushResult.DISABLED


async def test_a_network_error_is_not_delivered_and_the_endpoint_isnt_logged(caplog):
    def unavailable(request):
        raise httpx.ConnectError("unavailable", request=request)

    endpoint = "https://web.push.apple.com/capability-marker"
    async with httpx.AsyncClient(transport=httpx.MockTransport(unavailable)) as down:
        sender = WebPushSender(PRIVATE, ORIGIN, client=down)
        assert await sender.send(_device(endpoint), _message()) == PushResult.ERROR
    # Alembic's fileConfig, run by the integration fixtures, disables existing
    # loggers; this test needs httpx's logging on whatever ran before it.
    httpx_log = logging.getLogger("httpx")
    was_disabled, httpx_log.disabled = httpx_log.disabled, False
    try:
        with caplog.at_level(logging.INFO, logger="httpx"):
            ok = httpx.MockTransport(lambda request: httpx.Response(201))
            async with httpx.AsyncClient(transport=ok) as client:
                sender = WebPushSender(PRIVATE, ORIGIN, client=client)
                await sender.send(_device(endpoint), _message())
                await client.get("https://example.test/ordinary")
    finally:
        httpx_log.disabled = was_disabled
    assert "capability-marker" not in caplog.text
    assert "ordinary" in caplog.text


def test_the_key_setting_checks_the_key_and_never_shows_it():
    key = new_private_key()
    expected = (
        ec.derive_private_key(int.from_bytes(decode_key(key)), ec.SECP256R1())
        .public_key()
        .public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    )
    assert public_key_of(key) == encode_key(expected)
    assert key not in repr(Settings(vapid_private_key=key))
    with pytest.raises(ValueError, match="VAPID_PRIVATE_KEY"):
        Settings(vapid_private_key="not-a-key")


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        (datetime(2026, 11, 30, 17, 59, tzinfo=NY), False),
        (datetime(2026, 11, 30, 18, 0, tzinfo=NY), True),
        (datetime(2026, 11, 30, 19, 59, tzinfo=NY), True),
        # More than 2 hours late is dropped, not sent late.
        (datetime(2026, 11, 30, 20, 0, tzinfo=NY), False),
    ],
)
def test_a_reminder_is_due_for_two_hours_from_its_time(now, expected):
    assert due(time(18, 0), now) is expected
    assert due(None, now) is False


def test_a_late_time_never_carries_past_midnight():
    assert due(time(23, 30), datetime(2026, 12, 1, 0, 15, tzinfo=NY)) is False


def test_workout_copy_names_whats_open_calmly():
    assert workout_message("d", []) is None
    assert _message().body == "Upper A is still on today's plan."
    assert _message().payload(ORIGIN)["notification"]["navigate"] == f"{ORIGIN}/today"
    two = workout_message("d", [OpenWorkout("Upper B"), OpenWorkout("Easy run")])
    assert two is not None
    assert two.body == "Upper B and Easy run are still on today's plan."
    live = workout_message("d", [OpenWorkout("Lower A", in_progress=True)])
    assert live is not None
    assert live.body == "Lower A is still in progress. Finish it when you're done."


def test_logging_copy_names_whats_unrecorded():
    assert logging_message("d", no_meals=False, habits=[]) is None
    full = logging_message(
        "d", no_meals=True, habits=["Protein", "Steps", "Fish oil", "Creatine", "Sleep"]
    )
    assert full is not None
    assert full.body == (
        "Nothing logged for food today · Protein, Steps, Fish oil and 2 more"
        " not recorded."
    )
    assert full.tag == "logging-d"
    habits_only = logging_message("d", no_meals=False, habits=["Steps"])
    assert habits_only is not None
    assert habits_only.body == "Steps not recorded."
