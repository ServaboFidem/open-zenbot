"""Smaller copies of the pictures the chat shows, so the page never decodes a full-size original.

A museum's original can be a 9 MB, 5,279 x 6,703 JPEG: about 142 MB of pixels once a browser decodes it, for a
card a few hundred pixels wide, and a few of them made the chat stop answering. The GUI asks for one of two widths
(`SIZES`: a card, and the large viewer); the harness decodes the picture in a worker thread, scales it to fit that
box (a JPEG is scaled while it decodes, `draft`), turns it upright by its EXIF orientation, and answers a WebP with
no metadata. Save... still fetches the original. A picture already within the box, an animated one, or one Pillow
cannot read is answered as it came (`shrink` returns None). Copies are kept in memory, newest last, up to
`CACHE_BYTES` in all. Not `chat_files.to_webp`, which stores an upload (2,048 px, lossless first) and refuses
what it cannot convert; this only sizes a picture for the screen."""
from __future__ import annotations

import io
import threading
from collections import OrderedDict
from collections.abc import Hashable

from PIL import Image, ImageOps, UnidentifiedImageError

SIZES = (960, 2560)            # a chat card (up to about 650 CSS px, sharp on a scaled display), the large viewer
MAX_SOURCE = 60_000_000        # bytes read from a host or a file to make one copy; larger is refused
MAX_PIXELS = 150_000_000       # pixels in the source; larger is refused before it is decoded (a decompression bomb)
QUALITY = 82                   # WebP quality of a copy
CACHE_BYTES = 96_000_000       # copies kept in memory, all widths together
MIN_ENTRY = 1024               # what an entry counts for at least, so empty markers are evicted like any copy
STILL = {"JPEG", "PNG", "WEBP", "GIF", "BMP", "TIFF", "MPO"}


class TooLarge(ValueError):
    """The source passes MAX_SOURCE or MAX_PIXELS."""


def shrink(data: bytes, width: int) -> bytes | None:
    """A WebP of `data` fitted inside `width` x `width`, or None when the original should be sent as it is:
    already that small, animated, or not a picture Pillow reads. Raises TooLarge past MAX_SOURCE or MAX_PIXELS."""
    if len(data) > MAX_SOURCE:
        raise TooLarge("too large to preview")
    try:
        with Image.open(io.BytesIO(data)) as im:
            w, h = im.size
            if w * h > MAX_PIXELS:  # before the pass-through below: an animation this large is refused too
                raise TooLarge("too large to preview")
            if im.format not in STILL or getattr(im, "n_frames", 1) > 1:
                return None
            if max(w, h) <= width:
                return None
            if im.format in ("JPEG", "MPO"):
                im.draft("RGB", (width, width))  # decode at 1/2, 1/4 or 1/8 scale: far less memory and time
            im = ImageOps.exif_transpose(im)
            alpha = im.has_transparency_data  # an alpha channel, or a transparent colour (P, RGB and L PNGs alike)
            im = im.convert("RGBA" if alpha else "RGB")
            im.thumbnail((width, width), Image.Resampling.LANCZOS)
            out = io.BytesIO()
            im.save(out, "WEBP", quality=QUALITY, method=4)
            return out.getvalue()
    except TooLarge:
        raise
    except Image.DecompressionBombError:  # Pillow's own pixel limit, met at open: never send such a picture on as it is
        raise TooLarge("too large to preview") from None
    except (UnidentifiedImageError, OSError, ValueError):
        return None


class ThumbCache:
    """Copies by key, least recently used dropped first once the total passes `limit` bytes. Thread-safe."""

    def __init__(self, limit: int = CACHE_BYTES) -> None:
        self.limit = limit
        self._items: OrderedDict[Hashable, tuple[bytes, str]] = OrderedDict()
        self._size = 0
        self._lock = threading.Lock()

    def get(self, key: Hashable) -> tuple[bytes, str] | None:
        with self._lock:
            hit = self._items.get(key)
            if hit is not None:
                self._items.move_to_end(key)
            return hit

    def put(self, key: Hashable, data: bytes, kind: str) -> None:
        if _cost(data) > self.limit:
            return
        with self._lock:
            old = self._items.pop(key, None)
            if old is not None:
                self._size -= _cost(old[0])
            self._items[key] = (data, kind)
            self._size += _cost(data)
            while self._size > self.limit:
                _, (gone, _) = self._items.popitem(last=False)
                self._size -= _cost(gone)


def _cost(data: bytes) -> int:
    """What an entry counts for against the limit: its bytes, and at least MIN_ENTRY (a marker holds none)."""
    return max(len(data), MIN_ENTRY)
