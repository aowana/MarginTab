"""Native worker thread: hidden message window, global hotkeys, WinEvent hooks,
edge docking / auto-hide state machine and always-on-top pin manager.
"""

import copy
import ctypes
import os
import threading
import time
import traceback

from . import config as C
from . import winapi as W
from .easing import reveal_ease
from .hotkeys import parse_hotkey

# ---- commands posted to the hidden message window -------------------------
CMD_APPLY = 1
CMD_SHOW_ALL = 2
CMD_SET_ENABLED = 3
CMD_DOCK_FG = 4
CMD_UNDOCK_FG = 5
CMD_TOGGLE_PIN_FG = 6
CMD_TOGGLE_EXCLUDE_FG = 7
CMD_QUIT = 8
CMD_SHOW_WINDOW = 9
CMD_UNDOCK_WINDOW = 10
CMD_UNPIN_WINDOW = 11
CMD_MOVE_WINDOW = 12

HOTKEY_ACTIONS = [
    "dock_left",
    "dock_right",
    "dock_top",
    "dock_bottom",
    "undock",
    "pin_toggle",
    "show_all",
]
HOTKEY_ID = {name: i + 1 for i, name in enumerate(HOTKEY_ACTIONS)}

EDGE_NAMES = ["left", "right", "top", "bottom"]
EDGE_IDS = {name: i for i, name in enumerate(EDGE_NAMES)}
EDGE_LABELS = {"left": "左侧", "right": "右侧", "top": "顶部", "bottom": "底部"}

BANNED_CLASSES = {
    "Progman",
    "WorkerW",
    "Shell_TrayWnd",
    "Shell_SecondaryTrayWnd",
    "Shell_CharmWindow",
    "Windows.UI.Core.CoreWindow",
    "ApplicationFrameWindow",
    "Windows.Internal.Shell.TabProxyWindow",
    "XamlExplorerHostIslandWindow",
    "ForegroundStaging",
    "MarginTabMsgWnd",
    "MarginTabTrayWnd",
    "MarginTabStripWnd",
}


class Managed:
    __slots__ = (
        "hwnd", "edge", "state", "anim_from", "anim_to", "anim_hidden",
        "anim_start", "anim_dur", "wait_valid", "wait_start", "mon", "docked", "hidden",
        "orig", "strip", "strip_visible", "inset",
    )

    def __init__(self, hwnd, edge, mon, docked, hidden, orig=None, inset=(0, 0, 0, 0)):
        self.hwnd = hwnd
        self.edge = edge
        self.mon = mon
        self.docked = docked
        self.hidden = hidden
        self.orig = orig
        # invisible DWM border of the window: (left, top, right, bottom) offsets
        # between GetWindowRect and the visible frame (right/bottom are <= 0)
        self.inset = inset
        self.strip = 0
        self.strip_visible = False
        self.state = "visible"
        self.anim_from = docked
        self.anim_to = docked
        self.anim_hidden = False
        self.anim_start = 0.0
        self.anim_dur = 0.2
        self.wait_valid = False
        self.wait_start = 0.0


def _ease(t, hidden, reveal_fn=None):
    if hidden:
        if t < 0.5:
            return 4.0 * t * t * t
        u = -2.0 * t + 2.0
        return 1.0 - (u * u * u) / 2.0
    # reveal: the user-selectable curve from settings ("弹出曲线", built-in or
    # user-defined cubic-bezier)
    if reveal_fn is None:
        reveal_fn = reveal_ease("smooth")
    return reveal_fn(t)


class NativeThread(threading.Thread):
    def __init__(self, cfg, bridge, cfg_path=None):
        super().__init__(daemon=True, name="MarginTabNative")
        self._lock = threading.Lock()
        self._cfg = copy.deepcopy(cfg)
        self._prev_cfg = copy.deepcopy(cfg)
        self.bridge = bridge
        self.cfg_path = cfg_path or C.config_path()
        self.hwnd = 0
        self._ready = threading.Event()
        self.managed = {}
        self.pinned = {}
        self.hotkey_status = {}
        self._hooks = []
        self._event_cb = None
        self._wndproc_ref = None
        self._timer_interval = 0
        self._last_pin_check = 0.0
        self.last_fg = 0
        self._fg_hist = []
        # windows currently being moved / resized by the user while docked:
        # hwnd -> {"edge": ..., "rect": rect at drag start, "t": start time}
        self._drag = {}
        self._strip_brush = 0
        self._strip_wndproc_ref = None

    # ------------------------------------------------------------ logging
    def _log(self, text):
        try:
            with open(C.log_path(), "a", encoding="utf-8") as f:
                f.write("[%s] %s\n" % (time.strftime("%H:%M:%S"), text))
        except Exception:
            pass

    # ------------------------------------------------------------ public API
    def start(self, timeout=5.0):
        super().start()
        self._ready.wait(timeout)

    def get_config(self):
        with self._lock:
            return copy.deepcopy(self._cfg)

    def apply_config(self, cfg):
        with self._lock:
            self._prev_cfg = self._cfg
            self._cfg = copy.deepcopy(cfg)
        self._post(CMD_APPLY)

    def _post(self, cmd, arg=0):
        if self.hwnd:
            W.user32.PostMessageW(self.hwnd, W.WM_CMD, cmd, int(arg))

    def show_all(self):
        self._post(CMD_SHOW_ALL)

    def set_enabled(self, on):
        self._post(CMD_SET_ENABLED, 1 if on else 0)

    def dock_fg(self, edge):
        self._post(CMD_DOCK_FG, EDGE_IDS.get(edge, 0))

    def undock_fg(self):
        self._post(CMD_UNDOCK_FG)

    def toggle_pin_fg(self):
        self._post(CMD_TOGGLE_PIN_FG)

    def toggle_exclude_fg(self):
        self._post(CMD_TOGGLE_EXCLUDE_FG)

    def show_window(self, hwnd):
        self._post(CMD_SHOW_WINDOW, hwnd)

    def undock_window(self, hwnd):
        self._post(CMD_UNDOCK_WINDOW, hwnd)

    def unpin_window(self, hwnd):
        self._post(CMD_UNPIN_WINDOW, hwnd)

    def move_window(self, hwnd, edge):
        self._post(CMD_MOVE_WINDOW, (int(hwnd) << 3) | EDGE_IDS.get(edge, 0))

    def quit(self):
        self._post(CMD_QUIT)

    # ------------------------------------------------------------ thread main
    def run(self):
        self._wndproc_ref = W.WNDPROC(self._wndproc)
        hwnd, _ = W.register_message_window("MarginTabMsgWnd", "MarginTab", self._wndproc_ref)
        if not hwnd:
            self._log("failed to create message window")
            self._ready.set()
            return
        self.hwnd = hwnd
        self._strip_wndproc_ref = W.WNDPROC(self._strip_wndproc)
        W.register_popup_class("MarginTabStripWnd", self._strip_wndproc_ref)
        self._strip_brush = W.gdi32.CreateSolidBrush(W.colorref(self._cfg["dock"].get("strip_color")))
        self._log("--- MarginTab native start ---")
        self._install_hooks()
        self._apply_hotkeys()
        self._set_timer(50)
        self._ready.set()

        # pin windows of auto-pin apps that are already running
        try:
            self._sync_auto_pin(set(), self._auto_pin_set(self._cfg))
        except Exception as e:
            self._log("auto pin startup error: %r" % (e,))
        # dock windows of auto-dock apps that are already running
        try:
            self._sync_auto_dock({}, self._auto_dock_map(self._cfg))
        except Exception as e:
            self._log("auto dock startup error: %r" % (e,))

        msg = W.MSG()
        while W.user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            W.user32.TranslateMessage(ctypes.byref(msg))
            W.user32.DispatchMessageW(ctypes.byref(msg))

        # cleanup
        for h in self._hooks:
            W.user32.UnhookWinEvent(h)
        self._hooks = []
        for hid in HOTKEY_ID.values():
            W.user32.UnregisterHotKey(self.hwnd, hid)
        for m in list(self.managed.values()):
            self._destroy_strip(m)
        if self._strip_brush:
            W.gdi32.DeleteObject(self._strip_brush)
            self._strip_brush = 0
        self._log("--- MarginTab native stop ---")

    def _install_hooks(self):
        self._event_cb = W.WINEVENTPROC(self._on_winevent)
        for ev in (
            W.EVENT_SYSTEM_MOVESIZESTART,
            W.EVENT_SYSTEM_MOVESIZEEND,
            W.EVENT_SYSTEM_FOREGROUND,
            W.EVENT_OBJECT_DESTROY,
        ):
            h = W.user32.SetWinEventHook(
                ev, ev, None, self._event_cb, 0, 0,
                W.WINEVENT_OUTOFCONTEXT | W.WINEVENT_SKIPOWNPROCESS,
            )
            if h:
                self._hooks.append(h)

    def _on_winevent(self, hook, event, hwnd, id_object, id_child, thread, t):
        try:
            if id_object != 0 or id_child != 0:
                return
            W.user32.PostMessageW(self.hwnd, W.WM_DOCK_EVENT, event, hwnd or 0)
        except Exception:
            pass

    # ------------------------------------------------------------ window proc
    def _wndproc(self, hwnd, msg, wp, lp):
        try:
            if msg == W.WM_HOTKEY:
                self._on_hotkey(int(wp))
                return 0
            if msg == W.WM_TIMER:
                self._on_timer()
                return 0
            if msg == W.WM_DOCK_EVENT:
                self._on_dock_event(int(wp), int(lp) & 0xFFFFFFFFFFFFFFFF)
                return 0
            if msg == W.WM_CMD:
                self._on_cmd(int(wp), int(lp) & 0xFFFFFFFFFFFFFFFF)
                return 0
            if msg == W.WM_CLOSE:
                W.user32.DestroyWindow(hwnd)
                return 0
            if msg == W.WM_DESTROY:
                W.user32.PostQuitMessage(0)
                return 0
        except Exception as e:
            self._log("wndproc error: %r\n%s" % (e, traceback.format_exc()))
        return W.user32.DefWindowProcW(hwnd, msg, wp, lp)

    # ------------------------------------------------------------ commands
    def _on_cmd(self, cmd, arg):
        if cmd == CMD_APPLY:
            self._apply_config_live()
        elif cmd == CMD_SHOW_ALL:
            self._show_all()
        elif cmd == CMD_SET_ENABLED:
            self._set_enabled(bool(arg))
        elif cmd == CMD_DOCK_FG:
            self._dock_foreground(EDGE_NAMES[arg] if 0 <= arg < len(EDGE_NAMES) else "left")
        elif cmd == CMD_UNDOCK_FG:
            self._undock_foreground()
        elif cmd == CMD_TOGGLE_PIN_FG:
            self._toggle_pin_fg()
        elif cmd == CMD_TOGGLE_EXCLUDE_FG:
            self._toggle_exclude_fg()
        elif cmd == CMD_SHOW_WINDOW:
            m = self.managed.get(arg)
            if m and m.state in ("hidden", "hiding"):
                self._reveal(m, "reveal by button")
        elif cmd == CMD_UNDOCK_WINDOW:
            if arg in self.managed:
                title = self._win_title(arg)
                self._remove_managed(arg, restore=True)
                self._emit_docked()
                self.bridge.hud.emit("已取消停靠：%s" % title)
        elif cmd == CMD_UNPIN_WINDOW:
            self._unpin_window(arg)
        elif cmd == CMD_MOVE_WINDOW:
            hwnd = arg >> 3
            edge_id = arg & 7
            self._move_window(hwnd, EDGE_NAMES[edge_id] if 0 <= edge_id < len(EDGE_NAMES) else "left")
        elif cmd == CMD_QUIT:
            W.user32.DestroyWindow(self.hwnd)

    def _set_enabled(self, on):
        with self._lock:
            cfg = copy.deepcopy(self._cfg)
            cfg["enabled"] = bool(on)
            self._cfg = cfg
        C.save(self._cfg, self.cfg_path)
        if not on:
            for hwnd in list(self.managed):
                self._remove_managed(hwnd, restore=True)
            self._emit_docked()
        else:
            try:
                self._sync_auto_dock({}, self._auto_dock_map(self._cfg))
            except Exception as e:
                self._log("auto dock enable error: %r" % (e,))
        self.bridge.enabledChanged.emit(bool(on))
        self._log("enabled -> %s" % on)

    def _apply_config_live(self):
        cfg = self._cfg
        self._update_strip_style()
        if not cfg.get("enabled", True):
            for hwnd in list(self.managed):
                self._remove_managed(hwnd, restore=True)
        else:
            for hwnd, m in list(self.managed.items()):
                if (not self._eligible(hwnd)) or (not cfg["dock"]["edges"].get(m.edge, True)):
                    self._remove_managed(hwnd, restore=True)
        self._refresh_strips()
        self._emit_docked()
        if self._prev_cfg.get("hotkeys") != cfg.get("hotkeys"):
            self._apply_hotkeys()

        old_auto = self._auto_pin_set(self._prev_cfg)
        new_auto = self._auto_pin_set(cfg)
        if old_auto != new_auto:
            self._sync_auto_pin(old_auto, new_auto)
        old_ad = self._auto_dock_map(self._prev_cfg)
        new_ad = self._auto_dock_map(cfg)
        if old_ad != new_ad:
            self._sync_auto_dock(old_ad, new_ad)
        self._prev_cfg = copy.deepcopy(cfg)
        self.bridge.enabledChanged.emit(bool(cfg.get("enabled", True)))

    # ------------------------------------------------------------ hotkeys
    def _apply_hotkeys(self):
        status = {}
        for hid in HOTKEY_ID.values():
            W.user32.UnregisterHotKey(self.hwnd, hid)
        for action, hid in HOTKEY_ID.items():
            text = self._cfg.get("hotkeys", {}).get(action, "")
            parsed = parse_hotkey(text)
            if not parsed:
                status[action] = None
                continue
            mods, vk = parsed
            ok = bool(W.user32.RegisterHotKey(self.hwnd, hid, mods | W.MOD_NOREPEAT, vk))
            status[action] = ok
            if not ok:
                self._log("hotkey register failed: %s = %s" % (action, text))
        self.hotkey_status = status
        self.bridge.hotkeysChanged.emit(dict(status))

    def _on_hotkey(self, hid):
        action = None
        for a, i in HOTKEY_ID.items():
            if i == hid:
                action = a
                break
        if not action:
            return
        self._log("hotkey: %s" % action)
        if action.startswith("dock_"):
            self._dock_foreground(action.split("_", 1)[1])
        elif action == "undock":
            self._undock_foreground()
        elif action == "pin_toggle":
            self._toggle_pin_fg()
        elif action == "show_all":
            self._show_all()

    # ------------------------------------------------------------ dock logic
    def _eligible(self, hwnd):
        if not hwnd or hwnd == self.hwnd:
            return False
        if not W.user32.IsWindow(hwnd) or not W.user32.IsWindowVisible(hwnd):
            return False
        if W.get_pid(hwnd) == os.getpid():
            return False
        if W.user32.GetAncestor(hwnd, W.GA_ROOT) != hwnd:
            return False
        if W.user32.GetParent(hwnd):
            return False
        if W.user32.GetWindow(hwnd, W.GW_OWNER):
            return False
        style = W.user32.GetWindowLongW(hwnd, W.GWL_STYLE)
        if style & W.WS_CHILD:
            return False
        ex = W.user32.GetWindowLongW(hwnd, W.GWL_EXSTYLE)
        if ex & (W.WS_EX_TOOLWINDOW | W.WS_EX_NOACTIVATE):
            return False
        if W.is_cloaked(hwnd):
            return False
        r = W.get_rect(hwnd)
        if not r or (r[2] - r[0]) < 100 or (r[3] - r[1]) < 100:
            return False
        cls = W.get_class(hwnd)
        if cls in BANNED_CLASSES:
            return False
        proc, _ = W.get_process(hwnd)
        cfg = self._cfg
        if C.is_excluded(cfg, proc, cls):
            return False
        if cfg["dock"].get("whitelist_only") and not C.is_kept(cfg, proc, cls):
            return False
        return True

    def _target_window(self):
        """Foreground window, or the last external foreground window when our
        own GUI window currently has focus (e.g. a button click in settings)."""
        fg = W.get_foreground()
        if fg and fg != self.hwnd and W.get_pid(fg) != os.getpid():
            return fg
        lf = self.last_fg
        if lf and W.user32.IsWindow(lf) and W.user32.IsWindowVisible(lf):
            return lf
        return fg or 0

    def _win_title(self, hwnd):
        t = W.get_title(hwnd) or W.get_process(hwnd)[0] or "窗口"
        return t if len(t) <= 24 else t[:23] + "…"

    def _dock_foreground(self, edge):
        cfg = self._cfg
        if not cfg.get("enabled", True):
            return
        hwnd = self._target_window()
        if not hwnd or hwnd == self.hwnd:
            return
        if not cfg["dock"]["edges"].get(edge, True):
            self.bridge.toast.emit("无法停靠", "「%s」边缘已在设置中禁用" % EDGE_LABELS.get(edge, edge))
            return
        # 对已停靠的同一个窗口再按一次相同快捷键 → 取消停靠；按其他方向 → 换边停靠
        if hwnd in self.managed:
            m = self.managed[hwnd]
            if m.edge == edge:
                title = self._win_title(hwnd)
                self._remove_managed(hwnd, restore=True)
                self._emit_docked()
                self._log("undock by hotkey: 0x%X" % hwnd)
                self.bridge.hud.emit("已取消停靠：%s" % title)
            else:
                orig = m.orig
                self._remove_managed(hwnd, restore=False)
                self._dock(hwnd, edge, orig=orig, hud_prefix="已切换到")
            return
        if W.user32.IsIconic(hwnd) or W.user32.IsZoomed(hwnd):
            self.bridge.toast.emit("无法停靠", "最大化或最小化的窗口不能停靠，请先还原窗口")
            return
        if not self._eligible(hwnd):
            proc, _ = W.get_process(hwnd)
            cls = W.get_class(hwnd)
            if C.is_excluded(cfg, proc, cls):
                self.bridge.toast.emit("无法停靠", "%s 在排除名单中" % (proc or "该应用"))
            elif cfg["dock"].get("whitelist_only") and not C.is_kept(cfg, proc, cls):
                self.bridge.toast.emit("无法停靠", "%s 不在保留名单中" % (proc or "该应用"))
            return
        self._dock(hwnd, edge)

    def _calc_inset(self, hwnd, r):
        """Invisible DWM border (shadow / resize frame) of the window: offsets
        between GetWindowRect and the visible frame (right/bottom are <= 0)."""
        inset = (0, 0, 0, 0)
        ext = W.get_visible_frame(hwnd)
        if ext:
            ins = (ext[0] - r[0], ext[1] - r[1], ext[2] - r[2], ext[3] - r[3])
            if all(-40 <= v <= 40 for v in ins) and (ext[2] - ext[0]) >= 50 and (ext[3] - ext[1]) >= 50:
                inset = ins
        return inset

    def _dock(self, hwnd, edge, orig=None, hud_prefix="已停靠到"):
        cfg = self._cfg
        r = W.get_rect(hwnd)
        mon = W.get_monitor_rect(hwnd)
        if not r or not mon:
            return False
        w = r[2] - r[0]
        h = r[3] - r[1]
        if orig is None:
            orig = r
        ox = max(mon[0], min(orig[0], mon[2] - w))
        oy = max(mon[1], min(orig[1], mon[3] - h))
        keep = bool(cfg["dock"].get("keep_position", True))
        if keep:
            # The revealed window stays exactly where it was before docking
            # (so it does not jump to the screen edge, which matters on ultra-wide
            # monitors); it slides in from behind the edge and the empty gap
            # between the edge and the window counts as part of the window
            # (see _gap_rect).  The hidden position is fully off-screen at the edge.
            docked = (ox, oy, ox + w, oy + h)
            if edge == "left":
                hidden = (mon[0] - w, oy, mon[0], oy + h)
            elif edge == "right":
                hidden = (mon[2], oy, mon[2] + w, oy + h)
            elif edge == "top":
                hidden = (ox, mon[1] - h, ox + w, mon[1])
            else:  # bottom
                hidden = (ox, mon[3], ox + w, mon[3] + h)
        elif edge == "left":
            docked = (mon[0], oy, mon[0] + w, oy + h)
            hidden = (mon[0] - w, oy, mon[0], oy + h)
        elif edge == "right":
            docked = (mon[2] - w, oy, mon[2], oy + h)
            hidden = (mon[2], oy, mon[2] + w, oy + h)
        elif edge == "top":
            docked = (ox, mon[1], ox + w, mon[1] + h)
            hidden = (ox, mon[1] - h, ox + w, mon[1])
        else:  # bottom
            docked = (ox, mon[3] - h, ox + w, mon[3])
            hidden = (ox, mon[3], ox + w, mon[3] + h)

        # DWM invisible borders (shadow / resize frame): the visible window is
        # smaller than GetWindowRect, the strip must follow the visible frame
        inset = self._calc_inset(hwnd, r)

        m = Managed(hwnd, edge, mon, docked, hidden, orig=orig, inset=inset)
        self.managed[hwnd] = m
        self._start_anim(m, docked, False)
        self._log("docked: 0x%X edge=%s" % (hwnd, edge))
        self._emit_docked()
        self.bridge.hud.emit("%s%s：%s" % (hud_prefix, EDGE_LABELS.get(edge, edge), self._win_title(hwnd)))
        return True

    def _start_anim(self, m, target, to_hidden):
        cur = W.get_rect(m.hwnd)
        if not cur:
            return
        m.anim_from = (cur[0], cur[1])
        m.anim_to = (target[0], target[1])
        m.anim_hidden = to_hidden
        m.anim_start = time.perf_counter()
        m.anim_dur = max(0.03, self._cfg["dock"].get("animation_ms", 230) / 1000.0)
        m.state = "hiding" if to_hidden else "showing"
        m.wait_valid = False
        if to_hidden:
            self._release_focus(m)
            self._show_strip(m)
        else:
            self._hide_strip(m)

    def _release_focus(self, m):
        """Hand focus back when a docked window auto-hides while it is active.

        A hidden window must not stay the foreground window: otherwise typing
        would go into an invisible app and clicking its taskbar button would
        not bring it back.
        """
        hwnd = m.hwnd
        if W.get_foreground() != hwnd:
            return
        target = 0
        for h in self._fg_hist:
            if h == hwnd or h in self.managed:
                continue
            if not W.user32.IsWindow(h) or not W.user32.IsWindowVisible(h):
                continue
            if W.user32.IsIconic(h) or W.is_cloaked(h):
                continue
            if W.get_class(h) in BANNED_CLASSES:
                continue
            target = h
            break
        ok = W.release_foreground(hwnd, target)
        self._log("release focus: 0x%X -> 0x%X (%s)" % (hwnd, target, "ok" if ok else "failed"))

    def _advance_anim(self, m, now):
        t = (now - m.anim_start) / m.anim_dur
        if t >= 1.0:
            W.set_pos(m.hwnd, m.anim_to[0], m.anim_to[1])
            m.state = "hidden" if m.anim_hidden else "visible"
            m.wait_valid = False
            self._emit_docked()
            return
        dock = self._cfg["dock"]
        fn = reveal_ease(dock.get("reveal_curve", "smooth"), dock.get("custom_curves"))
        e = _ease(t, m.anim_hidden, fn)
        x = m.anim_from[0] + (m.anim_to[0] - m.anim_from[0]) * e
        y = m.anim_from[1] + (m.anim_to[1] - m.anim_from[1]) * e
        W.set_pos(m.hwnd, round(x), round(y))

    def _remove_managed(self, hwnd, restore=False):
        m = self.managed.pop(hwnd, None)
        self._drag.pop(hwnd, None)
        if m:
            self._destroy_strip(m)
            if restore:
                if m.orig:
                    W.set_window_rect(hwnd, m.orig)
                else:
                    W.set_pos(hwnd, m.docked[0], m.docked[1])

    def _hotzone_hit(self, m, cx, cy):
        rz = self._cfg["dock"].get("reveal_zone", 15)
        mon = m.mon
        rect = self._strip_rect(m)
        if rect is None:
            # strip hidden: use the docked window span along the edge
            t = max(4, int(self._cfg["dock"].get("visible_pixels", 8)))
            d = m.docked
            ins = m.inset
            if m.edge in ("left", "right"):
                rect = (d[0] + ins[0], d[1] + ins[1], t, max(20, (d[3] + ins[3]) - (d[1] + ins[1])))
            else:
                rect = (d[0] + ins[0], d[1] + ins[1], max(20, (d[2] + ins[2]) - (d[0] + ins[0])), t)
        x, y, w, h = rect
        pad = 12
        if m.edge == "left":
            return mon[0] <= cx < mon[0] + rz and y - pad <= cy <= y + h + pad
        if m.edge == "right":
            return mon[2] - rz <= cx < mon[2] and y - pad <= cy <= y + h + pad
        if m.edge == "top":
            return mon[1] <= cy < mon[1] + rz and x - pad <= cx <= x + w + pad
        return mon[3] - rz <= cy < mon[3] and x - pad <= cx <= x + w + pad

    def _gap_rect(self, m):
        """Keep-position mode: the empty strip between the screen edge and the
        revealed window counts as part of the window, so the mouse can be
        anywhere between the edge and the window without collapsing it.  Only
        the window's own span along the edge is included (the 'red box' on a
        left dock: from the screen edge to the window's left side, between the
        window's top and bottom) - not the whole screen height."""
        if not self._cfg["dock"].get("keep_position", True):
            return None
        d = m.docked
        mon = m.mon
        if m.edge == "left" and d[0] > mon[0]:
            return (mon[0], d[1], d[0], d[3])
        if m.edge == "right" and d[2] < mon[2]:
            return (d[2], d[1], mon[2], d[3])
        if m.edge == "top" and d[1] > mon[1]:
            return (d[0], mon[1], d[2], d[1])
        if m.edge == "bottom" and d[3] < mon[3]:
            return (d[0], d[3], d[2], mon[3])
        return None

    def _in_hover(self, m, r, cx, cy):
        """True when the cursor is over the window rect or over the edge gap."""
        if r is not None and W.point_in_rect(cx, cy, W.inflate(r, 8)):
            return True
        gap = self._gap_rect(m)
        return gap is not None and W.point_in_rect(cx, cy, W.inflate(gap, 8))

    def _fullscreen_foreground(self):
        fg = W.get_foreground()
        if not fg:
            return False
        cls = W.get_class(fg)
        if cls in ("Progman", "WorkerW", "Shell_TrayWnd"):
            return False
        if W.user32.IsZoomed(fg):
            # a maximized normal window is not a fullscreen app
            return False
        r = W.get_rect(fg)
        mon = W.get_monitor_rect(fg)
        if not r or not mon:
            return False
        return r[0] <= mon[0] and r[1] <= mon[1] and r[2] >= mon[2] and r[3] >= mon[3]

    def _reveal(self, m, reason="reveal"):
        hwnd = m.hwnd
        if W.user32.IsIconic(hwnd):
            # restore a minimized window (e.g. after "Show Desktop") without activating it
            W.user32.ShowWindow(hwnd, W.SW_SHOWNOACTIVATE)
            W.set_pos(hwnd, m.hidden[0], m.hidden[1])
        if W.get_foreground() != hwnd:
            # make sure the revealed window is not hidden behind another app
            # or behind the desktop's WorkerW after "Show Desktop"
            W.raise_window(hwnd)
        self._start_anim(m, m.docked, False)
        self._log("%s: 0x%X" % (reason, hwnd))
        self._emit_docked()

    def _undock_foreground(self):
        hwnd = self._target_window()
        if hwnd in self.managed:
            title = self._win_title(hwnd)
            self._remove_managed(hwnd, restore=True)
            self._emit_docked()
            self._log("undock: 0x%X" % hwnd)
            self.bridge.hud.emit("已取消停靠：%s" % title)

    def _move_window(self, hwnd, edge):
        m = self.managed.get(hwnd)
        if not m or m.edge == edge:
            return
        if not self._cfg.get("enabled", True):
            return
        if not self._cfg["dock"]["edges"].get(edge, True):
            self.bridge.toast.emit("无法停靠", "「%s」边缘已在设置中禁用" % EDGE_LABELS.get(edge, edge))
            return
        orig = m.orig
        self._remove_managed(hwnd, restore=False)
        self._dock(hwnd, edge, orig=orig, hud_prefix="已切换到")

    def _show_all(self):
        n = 0
        fg = W.get_foreground()
        for m in self.managed.values():
            if m.state in ("hidden", "hiding"):
                if W.user32.IsIconic(m.hwnd):
                    W.user32.ShowWindow(m.hwnd, W.SW_SHOWNOACTIVATE)
                    W.set_pos(m.hwnd, m.hidden[0], m.hidden[1])
                if fg != m.hwnd:
                    W.raise_window(m.hwnd)
                self._start_anim(m, m.docked, False)
                n += 1
        self._emit_docked()
        self._log("show all")
        if n:
            self.bridge.hud.emit("已展开所有收起的窗口")

    # ------------------------------------------------------------ timer
    def _on_timer(self):
        now = time.perf_counter()
        animating = False
        cfg = self._cfg
        if self.managed:
            fg = W.get_foreground()
            cx, cy = W.cursor_pos()
            fullscreen = None
            for m in list(self.managed.values()):
                hwnd = m.hwnd
                if not W.user32.IsWindow(hwnd):
                    self._remove_managed(hwnd, restore=False)
                    self._emit_docked()
                    continue
                if hwnd in self._drag:
                    # the user is moving / resizing this window: do not touch it
                    continue
                if m.state in ("showing", "hiding"):
                    animating = True
                    self._advance_anim(m, now)
                    if m.state == "hiding" and m.anim_hidden:
                        # cursor came back while sliding out -> bring it back
                        r = W.get_rect(hwnd)
                        if self._in_hover(m, r, cx, cy):
                            self._reveal(m, "reveal by hover")
                    continue
                if m.state == "visible":
                    if not cfg.get("enabled", True):
                        continue
                    if W.user32.IsIconic(hwnd) or W.user32.IsZoomed(hwnd):
                        m.wait_valid = False
                        if W.user32.IsIconic(hwnd):
                            # e.g. "Show Desktop" (Win+D) minimized the window:
                            # switch to hidden state so the strip stays and hovering restores it
                            m.state = "hidden"
                            if self._strip_rect(m) is not None:
                                self._show_strip(m)
                            self._log("minimized -> hidden: 0x%X" % hwnd)
                            self._emit_docked()
                        continue
                    r = W.get_rect(hwnd)
                    inside = self._in_hover(m, r, cx, cy)
                    # auto-hide purely follows the mouse: a focused window also
                    # slides away once the cursor leaves it
                    if inside:
                        m.wait_valid = False
                    else:
                        if not m.wait_valid:
                            m.wait_valid = True
                            m.wait_start = now
                        elif (now - m.wait_start) * 1000.0 >= cfg["dock"].get("hide_delay_ms", 280):
                            self._start_anim(m, m.hidden, True)
                            self._log("hide: 0x%X" % hwnd)
                            self._emit_docked()
                elif m.state == "hidden":
                    if not cfg.get("enabled", True):
                        continue
                    if fullscreen is None:
                        fullscreen = bool(cfg["dock"].get("fullscreen_guard", True) and self._fullscreen_foreground())
                    if fullscreen:
                        if m.strip_visible:
                            self._hide_strip(m)
                        continue
                    if self._strip_rect(m) is None:
                        if m.strip_visible:
                            self._hide_strip(m)
                    elif (not m.strip_visible) or (m.strip and (W.user32.IsIconic(m.strip) or not W.user32.IsWindowVisible(m.strip))):
                        # also re-shows the strip if "Show Desktop" minimized/hid it
                        self._show_strip(m)
                    if self._hotzone_hit(m, cx, cy):
                        self._reveal(m, "reveal by hotzone")

        if now - self._last_pin_check > 0.5:
            self._last_pin_check = now
            self._maintain_pinned()

        want = 15 if animating else 50
        if want != self._timer_interval:
            self._set_timer(want)

    def _set_timer(self, ms):
        if self._timer_interval == ms:
            return
        if self._timer_interval:
            W.user32.KillTimer(self.hwnd, 1)
        W.user32.SetTimer(self.hwnd, 1, ms, None)
        self._timer_interval = ms

    # ------------------------------------------------------------ events
    def _on_dock_event(self, evt, hwnd):
        if evt == W.EVENT_SYSTEM_MOVESIZESTART:
            if hwnd in self.managed:
                self._on_drag_start(hwnd)
        elif evt == W.EVENT_SYSTEM_MOVESIZEEND:
            info = self._drag.pop(hwnd, None)
            if hwnd in self.managed:
                self._finish_drag_docked(hwnd, info or {"edge": self.managed[hwnd].edge, "rect": None})
            elif self._cfg.get("enabled", True) and self._cfg["dock"].get("auto_dock_drag"):
                self._try_dock_after_drag(hwnd)
        elif evt == W.EVENT_SYSTEM_FOREGROUND:
            if hwnd and hwnd != self.hwnd and W.get_class(hwnd) != "MarginTabStripWnd":
                if hwnd in self._fg_hist:
                    self._fg_hist.remove(hwnd)
                self._fg_hist.insert(0, hwnd)
                del self._fg_hist[6:]
            if hwnd and hwnd != self.hwnd and W.get_pid(hwnd) != os.getpid():
                self.last_fg = hwnd
            m = self.managed.get(hwnd)
            # ignore stale / duplicate foreground events (Windows sometimes reports
            # a window that is not really the foreground window)
            if m and m.state in ("hidden", "hiding") and hwnd == W.get_foreground() and self._cfg.get("enabled", True):
                self._reveal(m, "reveal by focus")
            self._on_foreground_pin(hwnd)
            self._on_foreground_dock(hwnd)
        elif evt == W.EVENT_OBJECT_DESTROY:
            changed = False
            if hwnd in self.managed:
                self._remove_managed(hwnd, restore=False)
                changed = True
            if hwnd in self.pinned:
                self.pinned.pop(hwnd, None)
                changed = True
                self._emit_pinned()
            if changed:
                self._emit_docked()

    def _on_drag_start(self, hwnd):
        """The user grabbed the title bar / border of a docked window to adjust
        its position or size: keep it docked and just follow the new geometry."""
        m = self.managed.get(hwnd)
        if not m:
            return
        if m.state != "visible":
            # collapsed or mid-animation (e.g. moved via the system menu):
            # bring it to its docked place first so the drag starts from there
            if m.state in ("hidden", "hiding"):
                W.set_pos(hwnd, m.docked[0], m.docked[1])
            m.state = "visible"
            m.anim_hidden = False
            m.wait_valid = False
            self._hide_strip(m)
            self._emit_docked()
        self._drag[hwnd] = {"edge": m.edge, "rect": W.get_rect(hwnd), "t": time.perf_counter()}
        self._log("drag start (keep docked): 0x%X edge=%s" % (hwnd, m.edge))

    def _nearest_edge(self, r, mon, current):
        """After a move, keep the dock edge unless the window now clearly sits in
        the opposite half of the monitor (so the empty gap stays on the near
        side).  Only the axis of the current dock edge is considered, with a
        margin so small adjustments never flip the dock."""
        edges = self._cfg["dock"].get("edges", {})
        if current in ("left", "right"):
            lo, hi, a, b = mon[0], mon[2], r[0], r[2]
            other = "right" if current == "left" else "left"
        else:
            lo, hi, a, b = mon[1], mon[3], r[1], r[3]
            other = "bottom" if current == "top" else "top"
        if not edges.get(other, True):
            return current
        mid = (lo + hi) / 2.0
        pct = max(0, min(50, int(self._cfg["dock"].get("edge_switch_pct", 12))))
        margin = (hi - lo) * pct / 100.0
        center = (a + b) / 2.0
        if current in ("left", "top"):
            return other if center > mid + margin else current
        return other if center < mid - margin else current

    def _redock_in_place(self, m, edge, r, mon):
        """Adopt a new window rect for an already docked window (no animation,
        no focus change, same edge / strip)."""
        keep = bool(self._cfg["dock"].get("keep_position", True))
        w = r[2] - r[0]
        h = r[3] - r[1]
        if keep:
            docked = (r[0], r[1], r[2], r[3])
            if edge == "left":
                hidden = (mon[0] - w, r[1], mon[0], r[3])
            elif edge == "right":
                hidden = (mon[2], r[1], mon[2] + w, r[3])
            elif edge == "top":
                hidden = (r[0], mon[1] - h, r[2], mon[1])
            else:
                hidden = (r[0], mon[3], r[2], mon[3] + h)
        elif edge == "left":
            docked = (mon[0], r[1], mon[0] + w, r[3])
            hidden = (mon[0] - w, r[1], mon[0], r[3])
        elif edge == "right":
            docked = (mon[2] - w, r[1], mon[2], r[3])
            hidden = (mon[2], r[1], mon[2] + w, r[3])
        elif edge == "top":
            docked = (r[0], mon[1], r[2], mon[1] + h)
            hidden = (r[0], mon[1] - h, r[2], mon[1])
        else:
            docked = (r[0], mon[3] - h, r[2], mon[3])
            hidden = (r[0], mon[3], r[2], mon[3] + h)
        m.edge = edge
        m.mon = mon
        m.docked = docked
        m.hidden = hidden
        m.orig = r
        m.inset = self._calc_inset(m.hwnd, r)
        m.state = "visible"
        m.anim_from = docked
        m.anim_to = docked
        m.anim_hidden = False
        m.wait_valid = False
        if not keep and (r[0], r[1]) != (docked[0], docked[1]):
            # legacy flush mode: a docked window lives at the screen edge
            W.set_pos(m.hwnd, docked[0], docked[1])
        self._hide_strip(m)
        self._emit_docked()

    def _finish_drag_docked(self, hwnd, info):
        """A docked window was moved / resized by the user: stay docked with the
        new position and size instead of cancelling the docking."""
        m = self.managed.get(hwnd)
        if not m:
            return
        if not self._cfg.get("enabled", True):
            self._remove_managed(hwnd, restore=True)
            self._emit_docked()
            return
        if not W.user32.IsWindow(hwnd) or not W.user32.IsWindowVisible(hwnd):
            self._remove_managed(hwnd, restore=False)
            self._emit_docked()
            return
        r = W.get_rect(hwnd)
        mon = W.get_monitor_rect(hwnd)
        if not r or not mon:
            self._remove_managed(hwnd, restore=False)
            self._emit_docked()
            return
        if W.user32.IsIconic(hwnd) or W.user32.IsZoomed(hwnd):
            # maximized (e.g. dragged to the top edge) or minimized: a maximized
            # window cannot be docked, hand it back to Windows
            self._remove_managed(hwnd, restore=False)
            self._emit_docked()
            self._log("undock after drag (maximized/minimized): 0x%X" % hwnd)
            return
        dpi = W.get_dpi(hwnd)
        guard = int(self._cfg["dock"].get("snap_guard", 6) * dpi / 96)
        cx, cy = W.cursor_pos()
        if guard > 0 and W.point_in_rect(cx, cy, W.inflate(mon, guard)):
            cd = min(cx - mon[0], mon[2] - 1 - cx, cy - mon[1], mon[3] - 1 - cy)
            if cd < guard:
                # released in the outermost zone reserved for Windows Aero Snap
                self._remove_managed(hwnd, restore=False)
                self._emit_docked()
                self._log("undock after drag (system snap zone): 0x%X cd=%d" % (hwnd, cd))
                return
        start = info.get("rect")
        resized = bool(start) and (
            (r[2] - r[0]) != (start[2] - start[0]) or (r[3] - r[1]) != (start[3] - start[1])
        )
        # resizing keeps the dock edge; a pure move re-picks the edge closest to
        # the window's new place so the empty gap stays on the near side
        edge = m.edge if resized else self._nearest_edge(r, mon, m.edge)
        self._redock_in_place(m, edge, r, mon)
        self._log("keep docked after %s: 0x%X edge=%s rect=%s" % ("resize" if resized else "move", hwnd, edge, r))

    def _try_dock_after_drag(self, hwnd):
        if not self._eligible(hwnd):
            return
        if W.user32.IsIconic(hwnd) or W.user32.IsZoomed(hwnd):
            return
        r = W.get_rect(hwnd)
        mon = W.get_monitor_rect(hwnd)
        if not r or not mon:
            return
        cfg = self._cfg
        dpi = W.get_dpi(hwnd)
        magnet = int(cfg["dock"].get("magnet_distance", 40) * dpi / 96)
        guard = int(cfg["dock"].get("snap_guard", 6) * dpi / 96)
        cx, cy = W.cursor_pos()

        # Windows 10 Aero Snap fires when the mouse cursor touches the very last
        # pixel row/column of the screen (measured: x=0 snaps, x=1 does not).
        # The outermost `guard` px are therefore reserved for Windows Snap: if the
        # drag ends with the cursor in that outer zone, leave the window to Windows
        # and do not dock it.
        if guard > 0 and W.point_in_rect(cx, cy, W.inflate(mon, guard)):
            cd = min(cx - mon[0], mon[2] - 1 - cx, cy - mon[1], mon[3] - 1 - cy)
            if cd < guard:
                self._log("drag dock skipped (system snap zone): 0x%X cd=%d" % (hwnd, cd))
                return

        # cursor band: inside [guard, guard + magnet] from an edge
        cdist = {
            "left": cx - mon[0],
            "right": mon[2] - 1 - cx,
            "top": cy - mon[1],
            "bottom": mon[3] - 1 - cy,
        }
        edges = cfg["dock"]["edges"]
        cands = []
        for edge, wd in (
            ("left", r[0] - mon[0]),
            ("right", mon[2] - r[2]),
            ("top", r[1] - mon[1]),
            ("bottom", mon[3] - r[3]),
        ):
            if not edges.get(edge, True):
                continue
            cd = cdist[edge]
            if wd <= magnet or cd <= guard + magnet:
                cands.append((min(wd, cd), edge))
        if cands:
            cands.sort()
            self._dock(hwnd, cands[0][1])

    # ------------------------------------------------------------ pin
    def _pin_eligible(self, hwnd):
        if not hwnd or hwnd == self.hwnd:
            return False
        if not W.user32.IsWindow(hwnd) or not W.user32.IsWindowVisible(hwnd):
            return False
        if W.get_pid(hwnd) == os.getpid():
            return False
        if W.get_class(hwnd) in BANNED_CLASSES:
            return False
        if W.user32.IsIconic(hwnd):
            return False
        return True

    def _toggle_pin_fg(self):
        hwnd = self._target_window()
        if not self._pin_eligible(hwnd):
            return
        title = self._win_title(hwnd)
        if hwnd in self.pinned or W.is_topmost(hwnd):
            W.set_topmost(hwnd, False)
            self.pinned.pop(hwnd, None)
            self._log("unpin: 0x%X" % hwnd)
            self.bridge.hud.emit("已取消置顶：%s" % title)
        else:
            W.set_topmost(hwnd, True)
            proc, exe = W.get_process(hwnd)
            self.pinned[hwnd] = {
                "hwnd": hwnd,
                "process": proc,
                "exe": exe,
                "title": W.get_title(hwnd),
                "auto": False,
            }
            self._log("pin: 0x%X %s" % (hwnd, proc))
            self.bridge.hud.emit("已置顶：%s" % title)
        self._emit_pinned()

    def _unpin_window(self, hwnd):
        title = self._win_title(hwnd)
        if hwnd in self.pinned or W.is_topmost(hwnd):
            W.set_topmost(hwnd, False)
        self.pinned.pop(hwnd, None)
        self.bridge.hud.emit("已取消置顶：%s" % title)
        self._emit_pinned()

    def _maintain_pinned(self):
        changed = False
        for hwnd, info in list(self.pinned.items()):
            if not W.user32.IsWindow(hwnd) or not W.user32.IsWindowVisible(hwnd):
                self.pinned.pop(hwnd, None)
                changed = True
                continue
            if W.user32.IsIconic(hwnd):
                continue
            if not W.is_topmost(hwnd):
                W.set_topmost(hwnd, True)
            t = W.get_title(hwnd)
            if t and t != info.get("title"):
                info["title"] = t
                changed = True
        if changed:
            self._emit_pinned()

    def _auto_pin_set(self, cfg):
        return {(e.get("process") or "").lower() for e in cfg.get("auto_pin", []) if e.get("process")}

    def _on_foreground_pin(self, hwnd):
        if not hwnd or not self._pin_eligible(hwnd):
            return
        proc, _ = W.get_process(hwnd)
        if not proc:
            return
        cfg = self._cfg
        if C.is_excluded(cfg, proc, W.get_class(hwnd)):
            return
        if C.is_auto_pin(cfg, proc) and not W.is_topmost(hwnd):
            W.set_topmost(hwnd, True)
            _, exe = W.get_process(hwnd)
            self.pinned[hwnd] = {
                "hwnd": hwnd,
                "process": proc,
                "exe": exe,
                "title": W.get_title(hwnd),
                "auto": True,
            }
            self._log("auto pin: 0x%X %s" % (hwnd, proc))
            self._emit_pinned()

    def _sync_auto_pin(self, old_set, new_set):
        removed = old_set - new_set
        added = new_set - old_set
        changed = False
        if removed:
            for hwnd, info in list(self.pinned.items()):
                if info.get("auto") and (info.get("process") or "").lower() in removed:
                    W.set_topmost(hwnd, False)
                    self.pinned.pop(hwnd, None)
                    changed = True
        if added:
            for hwnd in W.enum_windows():
                if not self._pin_eligible(hwnd):
                    continue
                proc, exe = W.get_process(hwnd)
                if (proc or "").lower() in added:
                    if not W.is_topmost(hwnd):
                        W.set_topmost(hwnd, True)
                    self.pinned[hwnd] = {
                        "hwnd": hwnd,
                        "process": proc,
                        "exe": exe,
                        "title": W.get_title(hwnd),
                        "auto": True,
                    }
                    changed = True
        if changed:
            self._emit_pinned()

    # ------------------------------------------------------------ auto dock
    def _auto_dock_map(self, cfg):
        out = {}
        for e in cfg.get("auto_dock", []) or []:
            if not isinstance(e, dict):
                continue
            proc = (e.get("process") or "").lower()
            if not proc:
                continue
            edge = str(e.get("edge") or "left").lower()
            if edge not in ("left", "right", "top", "bottom"):
                edge = "left"
            out[proc] = edge
        return out

    def _auto_dock_window(self, hwnd, edge):
        """Dock a single window for the auto-dock feature (restores maximized windows first)."""
        if not self._cfg.get("enabled", True):
            return False
        if not self._cfg["dock"]["edges"].get(edge, True):
            return False
        if hwnd in self.managed:
            return False
        if not self._eligible(hwnd):
            return False
        if W.user32.IsIconic(hwnd):
            return False
        if W.user32.IsZoomed(hwnd):
            W.user32.ShowWindow(hwnd, W.SW_RESTORE)
        return self._dock(hwnd, edge)

    def _on_foreground_dock(self, hwnd):
        if not hwnd or not self._cfg.get("enabled", True):
            return
        if hwnd == self.hwnd or W.get_pid(hwnd) == os.getpid():
            return
        if hwnd in self.managed:
            return
        proc, _ = W.get_process(hwnd)
        edge = C.auto_dock_edge(self._cfg, proc)
        if not edge:
            return
        if self._auto_dock_window(hwnd, edge):
            self._log("auto dock: 0x%X %s -> %s" % (hwnd, proc, edge))

    def _sync_auto_dock(self, old_map, new_map):
        changed = False
        # removed apps -> restore and undock their windows
        for proc in set(old_map) - set(new_map):
            for hwnd in list(self.managed):
                p, _ = W.get_process(hwnd)
                if (p or "").lower() == proc:
                    self._remove_managed(hwnd, restore=True)
                    changed = True
        # edge changed for an existing app -> move its docked windows
        for proc in set(old_map) & set(new_map):
            edge = new_map[proc]
            if old_map[proc] == edge:
                continue
            if not self._cfg["dock"]["edges"].get(edge, True):
                continue
            for hwnd in list(self.managed):
                m = self.managed.get(hwnd)
                if not m or m.edge == edge:
                    continue
                p, _ = W.get_process(hwnd)
                if (p or "").lower() != proc:
                    continue
                orig = m.orig
                self._remove_managed(hwnd, restore=False)
                self._dock(hwnd, edge, orig=orig, hud_prefix="已切换到")
                changed = True
        # added apps -> dock their running windows now
        for proc in set(new_map) - set(old_map):
            edge = new_map[proc]
            if not self._cfg.get("enabled", True):
                continue
            for hwnd in W.enum_windows():
                p, _ = W.get_process(hwnd)
                if (p or "").lower() != proc:
                    continue
                if self._auto_dock_window(hwnd, edge):
                    self._log("auto dock: 0x%X %s -> %s" % (hwnd, proc, edge))
                    changed = True
        if changed:
            self._emit_docked()

    # ------------------------------------------------------------ exclude
    def _toggle_exclude_fg(self):
        hwnd = self._target_window()
        if not hwnd or hwnd == self.hwnd:
            return
        proc, _ = W.get_process(hwnd)
        cls = W.get_class(hwnd)
        if not proc:
            return
        with self._lock:
            cfg = copy.deepcopy(self._cfg)
            if C.is_excluded(cfg, proc, cls):
                C.remove_entry(cfg, "excluded", proc, "")
                added = False
            else:
                C.add_entry(cfg, "excluded", proc)
                added = True
            self._cfg = cfg
        C.save(self._cfg, self.cfg_path)
        if added and hwnd in self.managed:
            self._remove_managed(hwnd, restore=True)
        self._emit_docked()
        self.bridge.configChanged.emit()
        self.bridge.toast.emit(
            "排除名单已更新",
            ("%s 已加入排除名单" % proc) if added else ("%s 已移出排除名单" % proc),
        )
        self._log("exclude toggle: %s -> %s" % (proc, added))

    # ------------------------------------------------------------ strip overlay
    def _strip_rect(self, m):
        """Return (x, y, w, h) of the edge strip, or None when the strip is hidden."""
        cfg = self._cfg["dock"]
        t = max(4, int(cfg.get("visible_pixels", 8)))
        mode = cfg.get("strip_length_mode", "custom")
        if mode == "none":
            return None
        length = max(20, int(cfg.get("strip_length", 200)))
        mon = m.mon
        d = m.docked
        inset = m.inset
        if m.edge in ("left", "right"):
            full_a, full_b = mon[1], mon[3]
            # visible window span along the edge (without invisible DWM borders)
            win_a, win_b = d[1] + inset[1], d[3] + inset[3]
            x = mon[0] if m.edge == "left" else mon[2] - t
            vertical = True
        else:
            full_a, full_b = mon[0], mon[2]
            win_a, win_b = d[0] + inset[0], d[2] + inset[2]
            vertical = False
        full_span = max(20, full_b - full_a)
        win_span = max(20, win_b - win_a)
        if mode == "full":
            L = full_span
            start = full_a
        elif mode == "window":
            L = min(win_span, full_span)
            start = win_a
        else:  # custom
            L = min(length, full_span)
            start = win_a + (win_span - L) // 2
            start = max(full_a, min(start, full_b - L))
        if vertical:
            return (x, start, t, L)
        y = mon[1] if m.edge == "top" else mon[3] - t
        return (start, y, L, t)

    def _show_strip(self, m):
        rect = self._strip_rect(m)
        if rect is None:
            self._hide_strip(m)
            return
        if not self._strip_wndproc_ref:
            return
        if m.strip and not W.user32.IsWindow(m.strip):
            m.strip = 0
            m.strip_visible = False
        if not m.strip:
            m.strip = W.create_popup_window(
                "MarginTabStripWnd",
                W.WS_EX_LAYERED | W.WS_EX_TRANSPARENT | W.WS_EX_TOOLWINDOW
                | W.WS_EX_NOACTIVATE | W.WS_EX_TOPMOST,
                "MarginTabStrip",
            )
            if not m.strip:
                return
        x, y, w, h = rect
        opacity = max(10, min(100, int(self._cfg["dock"].get("strip_opacity", 95))))
        alpha = int(opacity * 255 / 100.0)
        radius = max(2, min(8, min(w, h) // 2))
        W.show_strip(m.strip, x, y, w, h, alpha, radius)
        m.strip_visible = True
        W.user32.InvalidateRect(m.strip, None, True)

    def _hide_strip(self, m):
        if m.strip:
            W.hide_window(m.strip)
        m.strip_visible = False

    def _destroy_strip(self, m):
        if m.strip:
            W.user32.DestroyWindow(m.strip)
            m.strip = 0
        m.strip_visible = False

    def _update_strip_style(self):
        if not self._strip_brush:
            return
        new = W.gdi32.CreateSolidBrush(W.colorref(self._cfg["dock"].get("strip_color")))
        if new:
            old = self._strip_brush
            self._strip_brush = new
            W.gdi32.DeleteObject(old)

    def _refresh_strips(self):
        for m in list(self.managed.values()):
            if m.strip_visible:
                self._show_strip(m)

    def _strip_wndproc(self, hwnd, msg, wp, lp):
        try:
            if msg == W.WM_NCHITTEST:
                return W.HTTRANSPARENT
            if msg == W.WM_ERASEBKGND:
                return 1
            if msg == W.WM_PAINT:
                ps = W.PAINTSTRUCT()
                hdc = W.user32.BeginPaint(hwnd, ctypes.byref(ps))
                if hdc:
                    rc = W.RECT()
                    W.user32.GetClientRect(hwnd, ctypes.byref(rc))
                    if self._strip_brush:
                        W.user32.FillRect(hdc, ctypes.byref(rc), self._strip_brush)
                    W.user32.EndPaint(hwnd, ctypes.byref(ps))
                return 0
        except Exception:
            pass
        return W.user32.DefWindowProcW(hwnd, msg, wp, lp)

    # ------------------------------------------------------------ emit
    def _emit_docked(self):
        items = []
        for hwnd, m in self.managed.items():
            if not W.user32.IsWindow(hwnd):
                continue
            proc, exe = W.get_process(hwnd)
            items.append(
                {
                    "hwnd": hwnd,
                    "title": W.get_title(hwnd) or proc,
                    "process": proc,
                    "exe": exe,
                    "edge": m.edge,
                    "state": "hidden" if m.state in ("hidden", "hiding") else "visible",
                }
            )
        self.bridge.dockedChanged.emit(items)

    def _emit_pinned(self):
        items = []
        for hwnd, info in self.pinned.items():
            if not W.user32.IsWindow(hwnd):
                continue
            d = dict(info)
            d["title"] = W.get_title(hwnd) or d.get("title") or d.get("process") or ""
            items.append(d)
        self.bridge.pinnedChanged.emit(items)
