"""Configuration persistence for MarginTab (JSON next to the app)."""

import copy
import json
import os
import sys

from .easing import REVEAL_CURVES


def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def config_path():
    return os.path.join(app_dir(), "config.json")


def log_path():
    return os.path.join(app_dir(), "margintab.log")


DEFAULT_HOTKEYS = {
    "dock_left": "Ctrl+Alt+Left",
    "dock_right": "Ctrl+Alt+Right",
    "dock_top": "Ctrl+Alt+Up",
    "dock_bottom": "Ctrl+Alt+Down",
    "undock": "Ctrl+Alt+D",
    "pin_toggle": "Ctrl+Alt+T",
    "show_all": "Ctrl+Alt+S",
}

DEFAULT_CONFIG = {
    "version": 3,
    "enabled": True,
    "theme": "auto",
    "dock": {
        "edges": {"left": True, "right": True, "top": True, "bottom": True},
        "auto_dock_drag": False,
        "magnet_distance": 40,
        "snap_guard": 6,
        "keep_position": True,
        "edge_switch_pct": 12,
        "visible_pixels": 8,
        "strip_color": "#29F1FF",
        "strip_opacity": 95,
        "strip_length_mode": "custom",
        "strip_length": 200,
        "reveal_zone": 15,
        "hide_delay_ms": 280,
        "animation_ms": 230,
        "reveal_curve": "smooth",
        "custom_curves": [],
        "fullscreen_guard": True,
        "whitelist_only": False,
    },
    "hotkeys": dict(DEFAULT_HOTKEYS),
    "excluded": [],
    "kept": [],
    "auto_pin": [],
    "auto_dock": [],
    "autostart": False,
}


def _merge(base, override):
    """Deep merge override into a copy of base (only for dict values)."""
    out = copy.deepcopy(base)
    if not isinstance(override, dict):
        return out
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        elif k in out:
            out[k] = copy.deepcopy(v)
    return out


def _clean_curve_id(cid, used, idx):
    cid = str(cid or "").strip()
    ok = bool(cid) and len(cid) <= 24 and all(ch.isalnum() or ch in "_-" for ch in cid)
    if ok and cid not in used:
        return cid
    n = idx + 1
    cid = "c%d" % n
    while cid in used:
        n += 1
        cid = "c%d" % n
    return cid


def _clean_curve_pt(v, default):
    try:
        x, y = float(v[0]), float(v[1])
    except Exception:
        return [float(default[0]), float(default[1])]
    if x != x or y != y:  # NaN
        return [float(default[0]), float(default[1])]
    return [round(max(0.0, min(1.0, x)), 4), round(max(-0.5, min(1.5, y)), 4)]


def _clean_custom_curves(raw):
    out = []
    used = set()
    if not isinstance(raw, list):
        return out
    for i, e in enumerate(raw[:30]):
        if not isinstance(e, dict):
            continue
        cid = _clean_curve_id(e.get("id"), used, i)
        name = str(e.get("name") or "").strip()[:24] or ("自定义曲线 %d" % (i + 1))
        p1 = _clean_curve_pt(e.get("p1"), (0.34, 1.35))
        p2 = _clean_curve_pt(e.get("p2"), (0.64, 1.0))
        out.append({"id": cid, "name": name, "p1": p1, "p2": p2})
        used.add(cid)
    return out


def load(path=None):
    path = path or config_path()
    data = {}
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            data = {}
    cfg = _merge(DEFAULT_CONFIG, data)
    # sanity clamps
    d = cfg["dock"]
    if int(data.get("version", 0) or 0) < 3 and int(d.get("visible_pixels", 5)) <= 5:
        d["visible_pixels"] = 8  # v2 默认 5px 太细，升级后换成更显眼的 8px
    cfg["version"] = 3
    d["visible_pixels"] = max(4, min(40, int(d.get("visible_pixels", 8))))
    d["strip_opacity"] = max(10, min(100, int(d.get("strip_opacity", 95))))
    d["strip_length"] = max(40, min(3000, int(d.get("strip_length", 200))))
    if d.get("strip_length_mode") not in ("custom", "full", "window", "none"):
        d["strip_length_mode"] = "custom"
    col = str(d.get("strip_color", "#29F1FF") or "").strip()
    if not (col.startswith("#") and len(col) == 7):
        col = "#29F1FF"
    try:
        int(col[1:], 16)
    except ValueError:
        col = "#29F1FF"
    d["strip_color"] = col.upper()
    if cfg.get("theme") not in ("auto", "light", "dark"):
        cfg["theme"] = "auto"
    d["reveal_zone"] = max(4, min(80, int(d.get("reveal_zone", 15))))
    d["hide_delay_ms"] = max(0, min(3000, int(d.get("hide_delay_ms", 280))))
    d["animation_ms"] = max(50, min(1000, int(d.get("animation_ms", 230))))
    d["custom_curves"] = _clean_custom_curves(d.get("custom_curves", []))
    rc = d.get("reveal_curve")
    if not isinstance(rc, str):
        rc = "smooth"
    if rc.startswith("custom:"):
        if rc[7:] not in {e["id"] for e in d["custom_curves"]}:
            rc = "smooth"
    elif rc not in REVEAL_CURVES:
        rc = "smooth"
    d["reveal_curve"] = rc
    d["magnet_distance"] = max(0, min(300, int(d.get("magnet_distance", 40))))
    d["snap_guard"] = max(0, min(60, int(d.get("snap_guard", 6))))
    _kp = d.get("keep_position", True)
    if isinstance(_kp, str):
        _kp = _kp.strip().lower() not in ("0", "false", "no", "off", "")
    d["keep_position"] = bool(_kp)
    try:
        d["edge_switch_pct"] = max(0, min(50, int(d.get("edge_switch_pct", 12))))
    except (TypeError, ValueError):
        d["edge_switch_pct"] = 12
    # auto dock list: [{process, edge, title?, exe?}]
    ad = []
    raw_ad = cfg.get("auto_dock", [])
    if isinstance(raw_ad, list):
        for e in raw_ad:
            if not isinstance(e, dict):
                continue
            proc = str(e.get("process") or "").strip()
            if not proc:
                continue
            edge = str(e.get("edge") or "left").lower()
            if edge not in ("left", "right", "top", "bottom"):
                edge = "left"
            item = {"process": proc, "edge": edge}
            if e.get("title"):
                item["title"] = str(e.get("title"))
            if e.get("exe"):
                item["exe"] = str(e.get("exe"))
            ad.append(item)
    cfg["auto_dock"] = ad
    return cfg


def save(cfg, path=None):
    path = path or config_path()
    try:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except Exception:
        pass


def _entry_matches(entry, process, cls):
    if not isinstance(entry, dict):
        return False
    ep = (entry.get("process") or "").lower()
    ec = (entry.get("class") or "").lower()
    if not ep:
        return False
    if ep != (process or "").lower():
        return False
    if ec and ec != (cls or "").lower():
        return False
    return True


def is_excluded(cfg, process, cls):
    return any(_entry_matches(e, process, cls) for e in cfg.get("excluded", []))


def is_kept(cfg, process, cls):
    return any(_entry_matches(e, process, cls) for e in cfg.get("kept", []))


def is_auto_pin(cfg, process):
    p = (process or "").lower()
    return any((e.get("process") or "").lower() == p for e in cfg.get("auto_pin", []))


def auto_dock_edge(cfg, process):
    """Return the configured auto-dock edge for a process, or None."""
    p = (process or "").lower()
    if not p:
        return None
    for e in cfg.get("auto_dock", []):
        if isinstance(e, dict) and (e.get("process") or "").lower() == p:
            edge = str(e.get("edge") or "left").lower()
            return edge if edge in ("left", "right", "top", "bottom") else "left"
    return None


def add_entry(cfg, key, process, cls="", title=""):
    """Add an app entry to 'excluded'/'kept'/'auto_pin'; returns True if added."""
    items = cfg.setdefault(key, [])
    for e in items:
        if (e.get("process") or "").lower() == process.lower() and (e.get("class") or "").lower() == (cls or "").lower():
            return False
    item = {"process": process}
    if cls:
        item["class"] = cls
    if title and key == "auto_pin":
        item["title"] = title
    items.append(item)
    return True


def remove_entry(cfg, key, process, cls=""):
    items = cfg.setdefault(key, [])
    before = len(items)
    items[:] = [
        e for e in items
        if not ((e.get("process") or "").lower() == process.lower()
                and (e.get("class") or "").lower() == (cls or "").lower())
    ]
    return len(items) != before
