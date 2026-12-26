"""Makes a safe copy of an image from a stranger (#357).

The copy is drawn again from the pixels, so nothing else of the upload survives:
no GPS position, camera or owner's name, and no hidden data after the image.

libvips does the work (through pyvips). It reads dozens of formats; we block all
its readers except the three we accept, so a fault in the others can't reach us.
"""

import logging
from dataclasses import dataclass

import pyvips

CLEAN_TYPE = "image/webp"
# Enough for a full-screen view of a screenshot, small enough for phones.
MAX_SIDE = 2000
QUALITY = 85
# A tiny file can announce a gigantic image and fill the memory ("decompression
# bomb"). Phone photos are JPEG and can be big; some PNG and WebP files must be
# decoded whole, so they get less.
MAX_PIXELS = {
    "jpegload_buffer": 60_000_000,
    "pngload_buffer": 24_000_000,
    "webpload_buffer": 24_000_000,
}

# Block every reader, then allow ours again. This holds for the whole process.
pyvips.operation_block_set("VipsForeignLoad", True)
for _reader in ("VipsForeignLoadJpeg", "VipsForeignLoadPng", "VipsForeignLoadWebp"):
    pyvips.operation_block_set(_reader, False)
# By default libvips remembers recent results; strangers' images must not stay in memory.
pyvips.cache_set_max(0)
# It writes several log lines per image about its inner steps; failures reach us as errors.
logging.getLogger("pyvips").setLevel(logging.ERROR)


class NotAnImageError(ValueError):
    """The file is no image we accept, is broken, or is far too large."""


@dataclass(frozen=True)
class CleanImage:
    """The new WebP file and its size on screen."""

    data: bytes
    width: int
    height: int


def clean_image(data: bytes, *, max_side: int = MAX_SIDE) -> CleanImage:
    """Decode, shrink and encode again as WebP. Slow: call it in a thread.

    Raises:
        NotAnImageError: See the class.
    """
    try:
        # This reads the header only. The pixels stream through in strips as the copy
        # is written, so most photos never sit in memory whole. A file that
        # ends too early is refused, not shown half grey (thumbnail_buffer ignores
        # that setting, so we don't use it).
        source = pyvips.Image.new_from_buffer(data, "", access="sequential", fail_on="truncated")
        if source.width * source.height > MAX_PIXELS[source.get("vips-loader")]:
            raise NotAnImageError("too many pixels")
        # Never enlarges. It also turns sideways photos (phones store a note to
        # turn them, and the note goes) and converts other colour spaces to sRGB.
        image = source.thumbnail_image(
            max_side, height=max_side, size="down", output_profile="srgb"
        )
        # See-through areas become white, readable on light and dark pages.
        if image.hasalpha():
            image = image.flatten(background=255)
        # keep="none": no EXIF, XMP or colour profile in the copy.
        clean = image.webpsave_buffer(Q=QUALITY, keep="none")
    except (pyvips.Error, KeyError) as exc:
        # KeyError: a reader that we don't list above.
        raise NotAnImageError(type(exc).__name__) from exc
    return CleanImage(clean, image.width, image.height)
