"""Hotkey string <-> Win32 modifier/VK mapping.

Canonical string format: "Ctrl+Alt+Left", "Ctrl+Shift+F5", "Win+Alt+P", ...
"""

MOD_ALT = 0x0001
MOD_CTRL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

# modifier name -> Win32 flag
MOD_NAMES = {"Alt": MOD_ALT, "Ctrl": MOD_CTRL, "Shift": MOD_SHIFT, "Win": MOD_WIN}
MOD_ORDER = ["Ctrl", "Alt", "Shift", "Win"]

# canonical key name -> virtual-key code
KEY_TO_VK = {}
VK_TO_KEY = {}

for _c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
    KEY_TO_VK[_c] = ord(_c)
for _c in "0123456789":
    KEY_TO_VK[_c] = ord(_c)
for _i in range(1, 13):
    KEY_TO_VK["F%d" % _i] = 0x6F + _i  # F1 = 0x70

_SPECIAL = {
    "Left": 0x25,
    "Up": 0x26,
    "Right": 0x27,
    "Down": 0x28,
    "Home": 0x24,
    "End": 0x23,
    "PageUp": 0x21,
    "PageDown": 0x22,
    "Insert": 0x2D,
    "Delete": 0x2E,
    "Space": 0x20,
    "Tab": 0x09,
    "Enter": 0x0D,
    "Backspace": 0x08,
    "Esc": 0x1B,
    "Pause": 0x13,
    "PrintScreen": 0x2C,
    "NumLock": 0x90,
    "ScrollLock": 0x91,
    "-": 0xBD,
    "=": 0xBB,
    "[": 0xDB,
    "]": 0xDD,
    "\\": 0xDC,
    ";": 0xBA,
    "'": 0xDE,
    ",": 0xBC,
    ".": 0xBE,
    "/": 0xBF,
    "`": 0xC0,
}
KEY_TO_VK.update(_SPECIAL)

for _name, _vk in KEY_TO_VK.items():
    VK_TO_KEY.setdefault(_vk, _name)


def parse_hotkey(text):
    """Parse a canonical hotkey string.

    Returns (mods, vk) or None when the string is empty/invalid.
    """
    if not text:
        return None
    parts = [p.strip() for p in text.split("+") if p.strip()]
    if not parts:
        return None
    mods = 0
    vk = None
    for p in parts:
        low = p.lower()
        if low in ("ctrl", "control"):
            mods |= MOD_CTRL
        elif low == "alt":
            mods |= MOD_ALT
        elif low == "shift":
            mods |= MOD_SHIFT
        elif low in ("win", "windows", "meta"):
            mods |= MOD_WIN
        else:
            name = _normalize_key_name(p)
            if name is None or vk is not None:
                return None
            vk = KEY_TO_VK[name]
    if vk is None:
        return None
    return (mods, vk)


def _normalize_key_name(p):
    if len(p) == 1:
        ch = p.upper()
        if ch in KEY_TO_VK:
            return ch
        if p in KEY_TO_VK:
            return p
    low = p.lower()
    for name in KEY_TO_VK:
        if name.lower() == low:
            return name
    return None


def format_hotkey(mods, key_name):
    parts = [m for m in MOD_ORDER if mods & MOD_NAMES[m]]
    parts.append(key_name)
    return "+".join(parts)


def is_valid_hotkey(text):
    return parse_hotkey(text) is not None
