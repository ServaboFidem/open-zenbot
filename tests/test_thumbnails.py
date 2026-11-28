"""The picture copies the chat shows instead of full-size originals (src/harness/thumbnails.py)."""
from __future__ import annotations

import io

import pytest
from PIL import Image

from src.harness import thumbnails
from src.harness.thumbnails import SIZES, ThumbCache, TooLarge, shrink


def picture(size: tuple[int, int], fmt: str = "JPEG", mode: str = "RGB", **save) -> bytes:
    out = io.BytesIO()
    Image.new(mode, size, (200, 120, 40) if mode == "RGB" else None).save(out, fmt, **save)
    return out.getvalue()


def opened(data: bytes) -> Image.Image:
    im = Image.open(io.BytesIO(data))
    im.load()
    return im


def test_a_large_jpeg_becomes_a_webp_within_the_box():
    small = shrink(picture((5279, 6703)), 960)
    im = opened(small)
    assert im.format == "WEBP" and max(im.size) == 960 and im.size == (756, 960)


def test_the_two_sizes_are_the_card_and_the_viewer():
    assert SIZES == (960, 2560)


def test_a_picture_already_within_the_box_is_sent_as_it_came():
    assert shrink(picture((800, 600)), 960) is None
    assert shrink(picture((960, 400)), 960) is None


def test_transparency_is_kept():
    im = opened(shrink(picture((2000, 1000), "PNG", "RGBA"), 960))
    assert im.mode == "RGBA" and im.size == (960, 480)


def test_exif_orientation_turns_the_copy_upright():
    exif = Image.Exif()
    exif[0x0112] = 6  # stored sideways: shown turned 90 degrees
    im = opened(shrink(picture((3000, 1000), exif=exif.tobytes()), 960))
    assert im.size == (320, 960)


def test_no_metadata_reaches_the_copy():
    exif = Image.Exif()
    exif[0x010F] = "Camera maker"
    im = opened(shrink(picture((3000, 2000), exif=exif.tobytes()), 960))
    assert not im.getexif() and "exif" not in im.info


def test_an_animated_gif_is_sent_as_it_came():
    frames = [Image.new("P", (2000, 2000), i) for i in range(2)]
    out = io.BytesIO()
    frames[0].save(out, "GIF", save_all=True, append_images=frames[1:])
    assert shrink(out.getvalue(), 960) is None


def test_bytes_that_are_not_a_picture_are_sent_as_they_came():
    assert shrink(b"<svg xmlns='http://www.w3.org/2000/svg'/>", 960) is None
    assert shrink(b"\xff\xd8 broken jpeg", 960) is None


def test_too_many_pixels_is_refused_not_sent_on(monkeypatch):
    monkeypatch.setattr(thumbnails, "MAX_PIXELS", 1000 * 1000)
    with pytest.raises(TooLarge):
        shrink(picture((1200, 1000)), 960)


def test_pillows_own_bomb_limit_is_refused_not_sent_on(monkeypatch):
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 100_000)  # Pillow raises at twice this, at open
    with pytest.raises(TooLarge):
        shrink(picture((1000, 1000), "PNG"), 960)


def test_too_many_bytes_is_refused_before_decoding(monkeypatch):
    monkeypatch.setattr(thumbnails, "MAX_SOURCE", 100)
    with pytest.raises(TooLarge):
        shrink(b"x" * 101, 960)


def test_the_cache_drops_the_least_recently_used_first():
    k = thumbnails.MIN_ENTRY
    cache = ThumbCache(limit=k * 5 // 2)
    cache.put("a", b"1" * k, "image/webp")
    cache.put("b", b"2" * k, "image/webp")
    assert cache.get("a") == (b"1" * k, "image/webp")  # a is now the newest
    cache.put("c", b"3" * k, "image/webp")  # three entries pass the limit: b goes
    assert cache.get("b") is None and cache.get("a") and cache.get("c")
    cache.put("huge", b"x" * (k * 3), "image/webp")  # larger than the whole cache: not kept
    assert cache.get("huge") is None and cache.get("a")


def test_an_animation_past_the_pixel_limit_is_refused_not_sent_on(monkeypatch):
    monkeypatch.setattr(thumbnails, "MAX_PIXELS", 1000 * 1000)
    frames = [Image.new("P", (1200, 1000), i) for i in range(2)]
    out = io.BytesIO()
    frames[0].save(out, "GIF", save_all=True, append_images=frames[1:])
    with pytest.raises(TooLarge):
        shrink(out.getvalue(), 960)


def test_a_png_with_a_transparent_colour_keeps_it():
    im = Image.new("RGB", (2000, 1000), (255, 0, 255))
    out = io.BytesIO()
    im.save(out, "PNG", transparency=(255, 0, 255))  # no alpha channel: one colour marked transparent
    copy = opened(shrink(out.getvalue(), 960))
    assert copy.mode == "RGBA" and copy.getpixel((10, 10))[3] == 0


def test_empty_markers_count_against_the_cache_limit():
    cache = ThumbCache(limit=thumbnails.MIN_ENTRY * 3)
    for key in "abcd":
        cache.put(key, b"", "too-large")
    assert cache.get("a") is None and all(cache.get(k) for k in "bcd")  # the oldest marker went
