"""Checking and re-encoding of uploaded images."""

import asyncio
import io
import struct
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageOps

# Pillow looks at the content, so the client's file name and type do not matter.
ALLOWED_FORMATS = ("JPEG", "PNG", "WEBP")
# A small file can unpack to a huge picture. The size is in the header, so the
# check runs before any pixel is decoded.
MAX_PIXELS = 60_000_000
OUTPUT_EXTENSION = "webp"
OUTPUT_CONTENT_TYPE = "image/webp"

# Decoding needs a lot of memory, so only two images are processed at a time.
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="image")


class InvalidImageError(Exception):
    """The file is not a readable JPEG, PNG or WebP image."""


class ImageTooLargeError(Exception):
    """The image has too many pixels."""


def _reencode(data: bytes, max_side: int) -> bytes:
    """Decode the image and write a clean WebP of at most ``max_side`` pixels."""
    try:
        with Image.open(io.BytesIO(data), formats=ALLOWED_FORMATS) as image:
            if image.width * image.height > MAX_PIXELS:
                raise ImageTooLargeError
            # Colour profiles of CMYK and grey images do not fit the RGB output.
            keep_profile = image.mode in ("RGB", "RGBA", "P")
            profile = image.info.get("icc_profile") if keep_profile else None
            # JPEG only: decode at a reduced size that is still large enough.
            image.draft("RGB", (max_side, max_side))
            # Turn the picture upright now, because the EXIF tag is removed.
            result = ImageOps.exif_transpose(image)
            result = result.convert(
                "RGBA" if result.has_transparency_data else "RGB"
            )
    except Image.DecompressionBombError as error:
        raise ImageTooLargeError from error
    except (OSError, SyntaxError, ValueError, EOFError, struct.error) as error:
        raise InvalidImageError from error

    result.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    # EXIF (with GPS), XMP and comments live here. None of it is written out.
    result.info.clear()
    output = io.BytesIO()
    result.save(output, "WEBP", quality=82, icc_profile=profile, exif=b"", xmp=b"")
    return output.getvalue()


async def reencode_image(data: bytes, max_side: int) -> bytes:
    """Validate an image and re-encode it without metadata, off the event loop.

    Raises:
        InvalidImageError: If the content is not a JPEG, PNG or WebP image.
        ImageTooLargeError: If it has more than ``MAX_PIXELS`` pixels.
    """
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_executor, _reencode, data, max_side)
