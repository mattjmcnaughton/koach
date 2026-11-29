"""Meal photos are re-encoded before the model sees them (AGT-6, PRIV-4).

The test photo carries a fake GPS position, a camera note with a canary and an
orientation tag. After re-encoding, none of its metadata is left, and the
orientation has been applied to the pixels instead.
"""

import base64
from io import BytesIO

import pytest
from PIL import ExifTags, Image, TiffImagePlugin

from koach.services.photos import (
    MAX_PIXELS,
    MAX_SIDE,
    PhotoUnreadableError,
    prepare,
    reencode,
)

CANARY = "canary-7f3c-exif"
# A made-up position: 40° 44' 54.4" N, 73° 59' 8.5" W.
LATITUDE = (40.0, 44.0, 54.4)


def gps_photo(width: int = 120, height: int = 80, fmt: str = "JPEG") -> bytes:
    """A synthetic photo with fake GPS, a canary note and orientation 6."""
    image = Image.new("RGB", (width, height), (200, 90, 40))
    # A dark left edge, to see where it ends up after rotating.
    image.paste((10, 10, 10), (0, 0, 10, height))
    exif = Image.Exif()
    exif[ExifTags.Base.ImageDescription] = CANARY
    exif[ExifTags.Base.Make] = "Synthetic camera"
    exif[ExifTags.Base.Orientation] = 6  # rotate 90° clockwise to view
    gps = exif.get_ifd(ExifTags.IFD.GPSInfo)
    gps[ExifTags.GPS.GPSLatitudeRef] = "N"
    gps[ExifTags.GPS.GPSLatitude] = tuple(
        TiffImagePlugin.IFDRational(v) for v in LATITUDE
    )
    gps[ExifTags.GPS.GPSLongitudeRef] = "W"
    gps[ExifTags.GPS.GPSLongitude] = tuple(
        TiffImagePlugin.IFDRational(v) for v in (73.0, 59.0, 8.5)
    )
    out = BytesIO()
    image.save(out, fmt, exif=exif)
    return out.getvalue()


def test_the_test_photo_carries_gps():
    with Image.open(BytesIO(gps_photo())) as original:
        exif = original.getexif()
        assert exif[ExifTags.Base.ImageDescription] == CANARY
        gps = exif.get_ifd(ExifTags.IFD.GPSInfo)
        assert [float(v) for v in gps[ExifTags.GPS.GPSLatitude]] == list(LATITUDE)


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP"])
def test_reencoding_drops_gps_and_every_other_tag(fmt):
    original = gps_photo(fmt=fmt)
    assert CANARY.encode() in original

    sent = reencode(original)

    assert CANARY.encode() not in sent
    assert b"Exif" not in sent
    assert b"Synthetic camera" not in sent
    with Image.open(BytesIO(sent)) as image:
        assert image.format == "JPEG"
        assert dict(image.getexif()) == {}
        assert image.getexif().get_ifd(ExifTags.IFD.GPSInfo) == {}
        assert "exif" not in image.info and "icc_profile" not in image.info
        # Orientation 6 is applied to the pixels: 120×80 now stands 80×120,
        # and the dark left edge is at the top.
        assert image.size == (80, 120)
        rgb = image.convert("L")
        assert rgb.getpixel((40, 2)) < 40  # ty: ignore[unsupported-operator]
        assert rgb.getpixel((40, 117)) > 80  # ty: ignore[unsupported-operator]


def test_a_large_photo_is_scaled_down_to_the_longest_side():
    sent = reencode(gps_photo(4000, 3000))
    with Image.open(BytesIO(sent)) as image:
        assert max(image.size) == MAX_SIDE
        assert image.size == (MAX_SIDE * 3 // 4, MAX_SIDE)


def test_a_photo_past_the_pixel_limit_is_refused_before_decoding():
    # A blank PNG is small on disk but would decode to MAX_PIXELS and more.
    out = BytesIO()
    Image.new("L", (5001, MAX_PIXELS // 5000)).save(out, "PNG")
    assert len(out.getvalue()) < 200_000
    with pytest.raises(PhotoUnreadableError):
        reencode(out.getvalue())


@pytest.mark.parametrize(
    "data",
    [b"not an image", b"GIF89a" + b"\0" * 40, b""],
    ids=["garbage", "gif", "empty"],
)
def test_what_is_not_a_photo_is_refused(data):
    with pytest.raises(PhotoUnreadableError):
        reencode(data)


@pytest.mark.anyio
async def test_prepare_refuses_what_is_not_base64():
    with pytest.raises(PhotoUnreadableError):
        await prepare("not base64 at all!")
    sent = await prepare(base64.b64encode(gps_photo()).decode())
    assert sent.startswith(b"\xff\xd8") and CANARY.encode() not in sent
