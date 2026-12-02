"""Web Push keys, the endpoint allowlist and payload encryption (T79, plan 4.4).

Ported from Aleph (`push_keys.py`, `domains/push_endpoint.py` and the
encryption in `services/push.py`). Pure, with no I/O: the sender in
`services/push.py` signs, posts and reads the answer.

- RFC 8291: the payload is encrypted to the browser's own keys, so the push
  service (Apple's, for an iPhone) can't read "protein not recorded".
- RFC 8292: VAPID identifies Koach to the push service with an ES256 key whose
  private half is the `VAPID_PRIVATE_KEY` Box secret.
"""

import base64
import os
import re
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

# The browsers' push services Koach posts to. An endpoint is a URL the browser
# gives us; without this list a stored endpoint could point Koach anywhere.
PROVIDER_HOSTS = (
    "push.apple.com",
    "fcm.googleapis.com",
    "push.services.mozilla.com",
    "notify.windows.com",
)


def encode_key(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def decode_key(value: str) -> bytes:
    """Canonical base64url, with or without padding; anything else is refused."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+={0,2}", value):
        raise ValueError("not a base64url key")
    bare = value.rstrip("=")
    raw = base64.b64decode(bare + "=" * (-len(bare) % 4), altchars=b"-_", validate=True)
    if encode_key(raw) != bare:
        raise ValueError("not a canonical base64url key")
    return raw


def public_bytes(key: ec.EllipticCurvePublicKey) -> bytes:
    return key.public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )


def subscription_keys(p256dh: str, auth: str) -> tuple[bytes, bytes]:
    """A subscription's P-256 public key and 16-byte auth secret, checked."""
    public, secret = decode_key(p256dh), decode_key(auth)
    if len(public) != 65 or public[0] != 4 or len(secret) != 16:
        raise ValueError("expected an uncompressed P-256 key and a 16-byte secret")
    ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), public)
    return public, secret


def load_private_key(value: str) -> ec.EllipticCurvePrivateKey:
    """A VAPID private key: the 32-byte P-256 scalar in base64url."""
    raw = decode_key(value)
    if len(raw) != 32:
        raise ValueError("VAPID_PRIVATE_KEY is not a 32-byte P-256 key")
    return ec.derive_private_key(int.from_bytes(raw), ec.SECP256R1())


def new_private_key() -> str:
    """A fresh VAPID private key, for `VAPID_PRIVATE_KEY`."""
    key = ec.generate_private_key(ec.SECP256R1())
    return encode_key(key.private_numbers().private_value.to_bytes(32))


def public_key_of(private_key: str) -> str:
    """The application server key browsers subscribe with."""
    return encode_key(public_bytes(load_private_key(private_key).public_key()))


def is_allowed_endpoint(url: str) -> bool:
    """HTTPS on a known push service, with no credentials, port or fragment.

    Characters parsers disagree on are refused before parsing.
    """
    if not url or len(url) > 2048 or re.search(r"[\s\\\x00-\x1f\x7f]", url):
        return False
    try:
        parsed = urlsplit(url)
    except ValueError:
        return False
    host = parsed.hostname or ""
    return (
        parsed.scheme == "https"
        and parsed.netloc.lower() == host
        and not parsed.fragment
        and bool(parsed.path)
        and all(
            re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", label)
            for label in host.split(".")
        )
        and any(host == h or host.endswith("." + h) for h in PROVIDER_HOSTS)
    )


def encrypt_payload(
    payload: bytes,
    public: bytes,
    auth: bytes,
    *,
    private_key: ec.EllipticCurvePrivateKey | None = None,
    salt: bytes | None = None,
) -> bytes:
    """One `aes128gcm` record (RFC 8291 3.4 and 4, RFC 8188 2).

    `private_key` and `salt` are only given by the test of RFC 8291's
    Appendix A; every send makes a fresh ephemeral key and salt.
    """
    if len(payload) > 3993:
        raise ValueError("the payload is over one Web Push record")
    private_key = private_key or ec.generate_private_key(ec.SECP256R1())
    salt = salt if salt is not None else os.urandom(16)
    if len(salt) != 16 or len(auth) != 16:
        raise ValueError("the salt and auth secret are 16 bytes")
    sender_public = public_bytes(private_key.public_key())
    receiver = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), public)
    shared = private_key.exchange(ec.ECDH(), receiver)
    ikm = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=auth,
        info=b"WebPush: info\0" + public + sender_public,
    ).derive(shared)
    cek = HKDF(
        algorithm=hashes.SHA256(),
        length=16,
        salt=salt,
        info=b"Content-Encoding: aes128gcm\0",
    ).derive(ikm)
    nonce = HKDF(
        algorithm=hashes.SHA256(),
        length=12,
        salt=salt,
        info=b"Content-Encoding: nonce\0",
    ).derive(ikm)
    return (
        salt
        + (4096).to_bytes(4)
        + bytes([65])
        + sender_public
        + AESGCM(cek).encrypt(nonce, payload + b"\x02", None)
    )
