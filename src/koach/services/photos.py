"""Meal photos: decoded, checked and re-encoded before the model sees them.

TDD 8 (meal photos), AGT-6, PRIV-4. A photo arrives as base64 in the Turn's
JSON body and lives only in memory for that request. Every photo is decoded
and written again as a fresh JPEG, which keeps the pixels and drops every byte
of metadata the camera wrote, EXIF location included. The orientation EXIF
names is applied to the pixels, so the photo still reads the right way up
without it. A photo larger than the model needs is scaled down first, which for
a JPEG also decodes it at a reduced size, and at most `DECODING_AT_ONCE` photos
decode at a time, so photos cannot crowd out the Box's memory.

Nothing here logs, and an error never quotes what it was given (U19).
"""

import asyncio
import base64
import binascii
from io import BytesIO

from PIL import Image, ImageOps

from koach.errors import AppError

MEDIA_TYPE = "image/jpeg"
# The longest side the model is sent; vision models scale larger photos down.
MAX_SIDE = 1568
# Pixels a photo may have, so a small file cannot expand into a huge image.
MAX_PIXELS = 25_000_000
_FORMATS = ("JPEG", "PNG", "WEBP")
# Photos decoded at once on this process, which is the whole Box.
DECODING_AT_ONCE = 2
_decoding = asyncio.Semaphore(DECODING_AT_ONCE)


class PhotoUnreadableError(AppError):
    status_code = 422
    code = "photo_unreadable"

    def __init__(self) -> None:
        super().__init__("That photo couldn't be read. Try another photo.")


def reencode(data: bytes) -> bytes:
    """`data` as a fresh JPEG with no metadata, at most `MAX_SIDE` a side."""
    try:
        with Image.open(BytesIO(data), formats=_FORMATS) as image:
            width, height = image.size
            if width * height > MAX_PIXELS:
                raise PhotoUnreadableError()
            # In place, and before any copy: a JPEG decodes at a reduced size.
            image.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
            upright = ImageOps.exif_transpose(image).convert("RGB")
    except PhotoUnreadableError:
        raise
    except Exception:
        # Whatever Pillow raises on a bad file; never its message, nor the bytes.
        raise PhotoUnreadableError() from None
    out = BytesIO()
    # A new image carries no `info`, so no EXIF, XMP or ICC bytes are written.
    Image.frombytes("RGB", upright.size, upright.tobytes()).save(
        out, "JPEG", quality=85, optimize=True
    )
    return out.getvalue()


async def prepare(photo: str) -> bytes:
    """Decode a Turn's base64 photo and re-encode it, off the event loop.

    `TurnIn` has already bounded its length.
    """
    try:
        data = base64.b64decode(photo, validate=True)
    except (binascii.Error, ValueError):
        raise PhotoUnreadableError() from None
    async with _decoding:
        return await asyncio.to_thread(reencode, data)
