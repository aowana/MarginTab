"""Reveal ("弹出") animation curves for docked windows.

The presets mirror the easing curves commonly used in After Effects' Graph
Editor: cubic-bezier curves (Linear / Cubic Out / Easy Ease / Quint Out /
Circ Out / Expo Out) plus the overshoot families (Back / Elastic / Bounce)
that AE produces with expressions.  Shared by the native animation timer and
the settings-page curve preview widget.
"""

import math


def _cubic_bezier(x1, y1, x2, y2):
    """Easing function for cubic-bezier(x1, y1, x2, y2) (CSS / AE handles)."""

    def sample_x(u):
        return 3.0 * (1.0 - u) * (1.0 - u) * u * x1 + 3.0 * (1.0 - u) * u * u * x2 + u * u * u

    def sample_y(u):
        return 3.0 * (1.0 - u) * (1.0 - u) * u * y1 + 3.0 * (1.0 - u) * u * u * y2 + u * u * u

    def ease(t):
        if t <= 0.0:
            return 0.0
        if t >= 1.0:
            return 1.0
        lo, hi = 0.0, 1.0
        u = t
        for _ in range(8):
            x = sample_x(u) - t
            if abs(x) < 1e-6:
                return sample_y(u)
            if x > 0.0:
                hi = u
            else:
                lo = u
            d = (
                3.0 * (1.0 - u) * (1.0 - u) * x1
                + 6.0 * (1.0 - u) * u * (x2 - x1)
                + 3.0 * u * u * (1.0 - x2)
            )
            if abs(d) < 1e-6:
                break
            nu = u - x / d
            u = nu if lo <= nu <= hi else (lo + hi) / 2.0
        for _ in range(30):
            x = sample_x(u)
            if abs(x - t) < 1e-6:
                break
            if x < t:
                lo = u
            else:
                hi = u
            u = (lo + hi) / 2.0
        return sample_y(u)

    return ease


def _back_out(t, s=1.70158):
    """Overshoots the target a little, then settles back (AE "Back Out")."""
    u = t - 1.0
    return 1.0 + (s + 1.0) * u * u * u + s * u * u


def _elastic_out(t):
    """Damped spring: a few decaying wobbles around the target."""
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0
    return 1.0 - math.exp(-6.5 * t) * math.cos(2.0 * math.pi * 1.5 * t)


def _bounce_out(t):
    """Ball-drop bounce: reaches the target, rebounds a few times."""
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0
    n1, d1 = 7.5625, 2.75
    if t < 1.0 / d1:
        return n1 * t * t
    if t < 2.0 / d1:
        t -= 1.5 / d1
        return n1 * t * t + 0.75
    if t < 2.5 / d1:
        t -= 2.25 / d1
        return n1 * t * t + 0.9375
    t -= 2.625 / d1
    return n1 * t * t + 0.984375


# id -> (label shown in the combo box, one-line description, easing function)
REVEAL_CURVES = {
    "smooth": (
        "平滑缓出（Cubic Out）",
        "开头快、结尾柔和停下（默认，与之前版本一致）",
        _cubic_bezier(0.33, 1.0, 0.68, 1.0),
    ),
    "expo": (
        "强力弹出（Expo Out）",
        "瞬间弹出，再慢慢滑到位，AE 常用的 Expo Out",
        _cubic_bezier(0.16, 1.0, 0.30, 1.0),
    ),
    "quint": (
        "迅捷落地（Quint Out）",
        "非常快的起步 + 很长的柔和减速",
        _cubic_bezier(0.22, 1.0, 0.36, 1.0),
    ),
    "circ": (
        "圆弧弹出（Circ Out）",
        "突然起步，末尾缓缓收住",
        _cubic_bezier(0.075, 0.82, 0.165, 1.0),
    ),
    "easy": (
        "缓入缓出（Easy Ease）",
        "AE 的 Easy Ease（F9）：慢慢起步、慢慢停下",
        _cubic_bezier(0.333, 0.0, 0.667, 1.0),
    ),
    "linear": (
        "线性（Linear）",
        "匀速滑出，没有加速减速",
        _cubic_bezier(0.0, 0.0, 1.0, 1.0),
    ),
    "back": (
        "回弹（Back Out）",
        "弹出时稍微冲过头，再退回来停住",
        _back_out,
    ),
    "elastic": (
        "弹簧（Elastic Out）",
        "像弹簧一样来回晃动几下再停住",
        _elastic_out,
    ),
    "bounce": (
        "弹跳（Bounce Out）",
        "到位后像小球落地一样弹几下",
        _bounce_out,
    ),
}

REVEAL_CURVE_IDS = list(REVEAL_CURVES.keys())


# default control points for a new user-defined curve (a soft overshoot)
CUSTOM_DEFAULT_P1 = (0.34, 1.35)
CUSTOM_DEFAULT_P2 = (0.64, 1.0)


def custom_ease(p1, p2):
    """Easing function for user-defined cubic-bezier control points.

    x must stay in [0, 1] (time cannot run backwards); y may leave [0, 1] so
    the curve can overshoot and come back like AE's Back / Elastic curves.
    """
    return _cubic_bezier(float(p1[0]), float(p1[1]), float(p2[0]), float(p2[1]))


def resolve_reveal(curve, custom_curves=None):
    """Return the easing function for a curve id.

    Built-in ids ("smooth", "expo", ...) map to REVEAL_CURVES; user-defined
    curves use "custom:<id>" and live in the dock config's custom_curves list.
    Anything unknown falls back to the default smooth curve.
    """
    if isinstance(curve, str) and curve.startswith("custom:"):
        cid = curve[7:]
        for e in custom_curves or []:
            try:
                if isinstance(e, dict) and str(e.get("id")) == cid:
                    p1 = e.get("p1") or CUSTOM_DEFAULT_P1
                    p2 = e.get("p2") or CUSTOM_DEFAULT_P2
                    return custom_ease(p1, p2)
            except Exception:
                break
        return REVEAL_CURVES["smooth"][2]
    entry = REVEAL_CURVES.get(curve)
    return entry[2] if entry else REVEAL_CURVES["smooth"][2]


def reveal_ease(curve, custom_curves=None):
    """Backward-compatible alias of resolve_reveal()."""
    return resolve_reveal(curve, custom_curves)
