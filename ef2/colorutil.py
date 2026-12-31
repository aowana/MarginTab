"""Colour helpers for MarginTab: dominant-colour extraction from app icons and
soft ("blurred") colour generation for the edge strip.

Pure Python (no Qt / Win32 imports) so both the native thread and the UI can
use the exact same algorithm.
"""

import colorsys
import re

HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


def is_hex_color(text):
    return isinstance(text, str) and bool(HEX_RE.match(text.strip()))


def hex_to_rgb(text):
    t = str(text or "").strip().lstrip("#")
    if len(t) != 6:
        return None
    try:
        return (int(t[0:2], 16), int(t[2:4], 16), int(t[4:6], 16))
    except ValueError:
        return None


def rgb_to_hex(rgb):
    try:
        r, g, b = (max(0, min(255, int(round(v)))) for v in rgb[:3])
    except Exception:
        return "#29F1FF"
    return "#%02X%02X%02X" % (r, g, b)


def dominant_color(pixels, width, height, alpha_threshold=128):
    """Pick the dominant vivid colour of an RGBA icon bitmap.

    ``pixels`` is a bytes-like object with 4 bytes per pixel in R, G, B, A
    order and ``width * height * 4`` bytes.  Transparent, near-black,
    near-white and grey pixels are ignored; the remaining pixels vote for one
    of 12 hue buckets, weighted by saturation and brightness.  Returns an
    ``(r, g, b)`` tuple or ``None`` when the icon has no usable colour.
    """
    if not pixels or width <= 0 or height <= 0:
        return None
    n = min(width * height, len(pixels) // 4)
    if n <= 0:
        return None
    weights = [0.0] * 12
    sums = [[0.0, 0.0, 0.0] for _ in range(12)]
    for i in range(n):
        j = i * 4
        r = pixels[j]
        g = pixels[j + 1]
        b = pixels[j + 2]
        a = pixels[j + 3]
        if a < alpha_threshold:
            continue
        h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
        if v < 0.18 or v > 0.97:
            continue
        if s < 0.18:
            continue
        w = s * (0.45 + 0.55 * v)
        k = int(h * 12) % 12
        weights[k] += w
        s3 = sums[k]
        s3[0] += r * w
        s3[1] += g * w
        s3[2] += b * w
    best = max(range(12), key=lambda k: weights[k])
    if weights[best] <= 0:
        return None
    w = weights[best]
    return (sums[best][0] / w, sums[best][1] / w, sums[best][2] / w)


def soft_color(rgb, saturation=0.62, value_min=0.72, value_max=0.90, whiten=0.10):
    """Soften a colour into a "blurred" strip colour: keep the hue, cap the
    saturation, lift the brightness into a comfortable band and mix a little
    white in.  Returns ``(r, g, b)``."""
    if not rgb:
        return None
    try:
        h, s, v = colorsys.rgb_to_hsv(rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0)
    except Exception:
        return None
    s = min(max(0.0, s), saturation)
    v = max(value_min, min(value_max, v))
    r, g, b = colorsys.hsv_to_rgb(h, s, v)
    r = r * (1.0 - whiten) + whiten
    g = g * (1.0 - whiten) + whiten
    b = b * (1.0 - whiten) + whiten
    return (r * 255.0, g * 255.0, b * 255.0)


def icon_strip_color(pixels, width, height):
    """RGBA icon bitmap -> soft strip colour hex string, or None."""
    rgb = dominant_color(pixels, width, height)
    if rgb is None:
        return None
    soft = soft_color(rgb)
    if soft is None:
        return None
    return rgb_to_hex(soft)
