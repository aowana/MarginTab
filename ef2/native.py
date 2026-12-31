"""Native worker thread: hidden message window, global hotkeys, WinEvent hooks,
edge docking / auto-hide state machine and always-on-top pin manager.
"""

import copy
import ctypes
import os
import threading
import time
import traceback

from . import colorutil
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
CMD_RESTORE_DOCKED = 13
CMD_UNDOCK_ALL = 14
CMD_DOCK_PROCESS = 15
CMD_MOVE_PROCESS = 16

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
        "orig", "strip", "strip_visible", "inset", "await_enter", "strip_color",
        "sticky",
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
        # colour of this window's strip (fixed, per-app or from the app icon)
        self.strip_color = None
        self.state = "visible"
        self.anim_from = docked
        self.anim_to = docked
        self.anim_hidden = False
        self.anim_start = 0.0
        self.anim_dur = 0.2
        self.wait_valid = False
        self.wait_start = 0.0
        # detached strip (start/center/end): window stays open after popping out
        # until the cursor has entered it at least once
        self.await_enter = False
        # explicitly revealed by the user (taskbar click / alt-tab): stay open
        # until the cursor reaches the window or another window gets focus
        self.sticky = False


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
        # config as last processed by the native thread (diff base for syncs such
        # as auto-dock / auto-pin / hotkeys); coalesces back-to-back apply_config
        # calls so a change is never swallowed by a later apply
        self._applied_cfg = copy.deepcopy(cfg)
        self._proc_dock_queue = []
        self._proc_move_queue = []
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
        # recently destroyed top-level windows (hwnd -> time): when the window
        # that had focus is closed, Windows hands the focus to the next window
        # (often a collapsed docked one) - that must not pop it out
        self._destroyed_at = {}
        # windows currently being moved / resized by the user while docked:
        # hwnd -> {"edge": ..., "rect": rect at drag start, "t": start time}
        self._drag = {}
        # window currently being moved / resized (any window): shows the magnet
        # distance preview while the cursor is near a dock edge
        self._drag_mon = None
        self._strip_brush = 0
        self._strip_brushes = {}          # colour hex -> HBRUSH
        self._icon_color_cache = {}       # process name -> soft icon colour hex or None
        self._strip_wndproc_ref = None
        # per-window strip colour overrides restored from the previous version
        # (hwnd -> "#RRGGBB"); cleared when the strip colour settings change
        self._strip_color_overrides = {}
        # docked windows saved by the previous version before an in-app update
        self._restore_queue = []
        # windows whose taskbar button is currently hidden by "在任务栏隐藏该软件"
        # (hwnd -> original ex-style, so it can be restored exactly)
        self._taskbar_hidden = {}
        self._taskbar_warned = set()
        self._last_taskbar_check = 0.0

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

    def undock_all(self):
        self._post(CMD_UNDOCK_ALL)

    def dock_process(self, process, edge="left"):
        """Dock all running windows of `process` right now (used when the user
        picks an app in "选择运行中的应用贴靠…")."""
        proc = (process or "").strip().lower()
        if not proc:
            return
        with self._lock:
            self._proc_dock_queue.append((proc, edge if edge in ("left", "right", "top", "bottom") else "left"))
        self._post(CMD_DOCK_PROCESS)

    def move_process(self, process, edge="left"):
        """Move every already-docked window of `process` to `edge` right now
        (used when the edge is switched in the desktop overlay)."""
        proc = (process or "").strip().lower()
        if not proc or edge not in ("left", "right", "top", "bottom"):
            return
        with self._lock:
            self._proc_move_queue.append((proc, edge))
        self._post(CMD_MOVE_PROCESS)

    def _drain_proc_move(self):
        while True:
            with self._lock:
                if not self._proc_move_queue:
                    return
                proc, edge = self._proc_move_queue.pop(0)
            try:
                self._move_process_now(proc, edge)
            except Exception as e:
                self._log("move process error: %r" % (e,))

    def _move_process_now(self, proc, edge):
        proc = (proc or "").lower()
        if not proc or not self._cfg.get("enabled", True):
            return 0
        if not self._cfg["dock"]["edges"].get(edge, True):
            return 0
        n = 0
        for hwnd in list(self.managed):
            m = self.managed.get(hwnd)
            if not m or m.edge == edge:
                continue
            if self._proc_of(hwnd) != proc:
                continue
            if self._move_managed_edge(hwnd, m, edge):
                n += 1
        if n:
            self._emit_docked()
        return n

    def _drain_proc_dock(self):
        while True:
            with self._lock:
                if not self._proc_dock_queue:
                    return
                proc, edge = self._proc_dock_queue.pop(0)
            try:
                self._dock_process_now(proc, edge)
            except Exception as e:
                self._log("dock process error: %r" % (e,))

    def _dock_process_now(self, proc, edge):
        proc = (proc or "").lower()
        if not proc or not self._cfg.get("enabled", True):
            return 0
        if not self._cfg["dock"]["edges"].get(edge, True):
            return 0
        n = 0
        for hwnd in W.enum_windows():
            p, _ = W.get_process(hwnd)
            if (p or "").lower() != proc:
                continue
            if self._auto_dock_window(hwnd, edge, allow_iconic=True):
                n += 1
                self._log("auto dock: 0x%X %s -> %s" % (hwnd, proc, edge))
        if n:
            self._emit_docked()
        return n

    def restore_docked(self, items):
        """Restore docked windows saved before an in-app update (list of dicts
        from snapshot_docked / docked_state.json).  Handled on the native
        thread; invalid / closed windows are skipped."""
        if not isinstance(items, list) or not items:
            return
        with self._lock:
            self._restore_queue = [dict(it) for it in items if isinstance(it, dict)]
        self._post(CMD_RESTORE_DOCKED)

    def snapshot_docked(self):
        """Return a JSON-serialisable snapshot of all docked windows (position /
        size / edge / hidden state / strip colour), used to restore them after
        the app updates itself."""
        try:
            return self._snapshot_now()
        except Exception as e:
            self._log("snapshot error: %r" % (e,))
            return []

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
        self._stop_drag_monitor()
        for h in self._hooks:
            W.user32.UnhookWinEvent(h)
        self._hooks = []
        for hid in HOTKEY_ID.values():
            W.user32.UnregisterHotKey(self.hwnd, hid)
        # restore taskbar buttons we hid, so no app is left without its button
        for hwnd in list(self._taskbar_hidden):
            try:
                self._set_taskbar_hidden(hwnd, False)
            except Exception:
                pass
        self._taskbar_hidden.clear()
        # put docked windows back where they were before quitting so a hidden
        # window is never left off-screen without its strip
        for hwnd in list(self.managed):
            try:
                self._remove_managed(hwnd, restore=True)
            except Exception:
                pass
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
        elif cmd == CMD_RESTORE_DOCKED:
            self._restore_pending()
        elif cmd == CMD_UNDOCK_ALL:
            self._undock_all_now()
        elif cmd == CMD_DOCK_PROCESS:
            self._drain_proc_dock()
        elif cmd == CMD_MOVE_PROCESS:
            self._drain_proc_move()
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
        prev = self._applied_cfg
        prev_dock = prev.get("dock", {})
        new_dock = cfg.get("dock", {})
        if any(prev_dock.get(k) != new_dock.get(k) for k in ("strip_color", "strip_color_mode", "app_colors")):
            # colour settings changed by the user: restored per-window colours
            # from the previous version no longer apply
            self._strip_color_overrides.clear()
        self._update_strip_style()
        if prev_dock.get("app_styles") != new_dock.get("app_styles"):
            # per-app styles changed: show / hide taskbar buttons accordingly
            try:
                self._sync_taskbar_hidden()
            except Exception as e:
                self._log("taskbar sync error: %r" % (e,))
        if self._drag_mon and (not cfg.get("enabled", True) or not cfg["dock"].get("auto_dock_drag")):
            self._stop_drag_monitor()
        if not cfg.get("enabled", True):
            for hwnd in list(self.managed):
                self._remove_managed(hwnd, restore=True)
        else:
            for hwnd, m in list(self.managed.items()):
                if (not self._eligible(hwnd)) or (not cfg["dock"]["edges"].get(m.edge, True)):
                    self._remove_managed(hwnd, restore=True)
        self._refresh_strips()
        self._emit_docked()
        if prev.get("hotkeys") != cfg.get("hotkeys"):
            self._apply_hotkeys()

        old_auto = self._auto_pin_set(prev)
        new_auto = self._auto_pin_set(cfg)
        if old_auto != new_auto:
            self._sync_auto_pin(old_auto, new_auto)
        old_ad = self._auto_dock_map(prev)
        new_ad = self._auto_dock_map(cfg)
        if old_ad != new_ad:
            self._sync_auto_dock(old_ad, new_ad)
        self._prev_cfg = copy.deepcopy(cfg)
        self._applied_cfg = copy.deepcopy(cfg)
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
        if ex & W.WS_EX_NOACTIVATE:
            return False
        if (ex & W.WS_EX_TOOLWINDOW) and hwnd not in self._taskbar_hidden:
            return False
        if W.is_cloaked(hwnd):
            return False
        # Minimized windows report a bogus (-32000) rect; they are still valid
        # docked windows (e.g. "Show Desktop" / minimized while docked) and
        # must not be dropped when the config is re-applied.
        if not W.user32.IsIconic(hwnd):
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

    def _restore_iconic_for_dock(self, hwnd):
        """Minimized windows report a bogus (-32000) rect: restore them (without
        stealing focus if possible) before measuring / docking."""
        try:
            if not W.user32.IsIconic(hwnd):
                return False
        except Exception:
            return False
        W.user32.ShowWindow(hwnd, W.SW_SHOWNOACTIVATE)
        time.sleep(0.08)
        if W.user32.IsIconic(hwnd):
            W.user32.ShowWindow(hwnd, W.SW_RESTORE)
            time.sleep(0.08)
        return True

    def _dock(self, hwnd, edge, orig=None, hud_prefix="已停靠到", mon=None):
        cfg = self._cfg
        if W.user32.IsIconic(hwnd):
            self._restore_iconic_for_dock(hwnd)
        r = W.get_rect(hwnd)
        mon = mon or W.get_monitor_rect(hwnd)
        if not r or not mon:
            return False
        w = r[2] - r[0]
        h = r[3] - r[1]
        if orig is None:
            orig = r
        ox = max(mon[0], min(orig[0], mon[2] - w))
        oy = max(mon[1], min(orig[1], mon[3] - h))
        keep = bool(cfg["dock"].get("keep_position", True))
        # DWM invisible borders (shadow / resize frame): the visible window is
        # smaller than GetWindowRect, the strip must follow the visible frame
        inset = self._calc_inset(hwnd, r)
        if keep:
            # The revealed window stays exactly where it was before docking
            # (so it does not jump to the screen edge, which matters on ultra-wide
            # monitors).  The hidden position is fully off-screen at the edge,
            # anchored at the strip so the window slides out diagonally from
            # the strip (see _hidden_rect).
            docked = (ox, oy, ox + w, oy + h)
        elif edge == "left":
            docked = (mon[0], oy, mon[0] + w, oy + h)
        elif edge == "right":
            docked = (mon[2] - w, oy, mon[2], oy + h)
        elif edge == "top":
            docked = (ox, mon[1], ox + w, mon[1] + h)
        else:  # bottom
            docked = (ox, mon[3] - h, ox + w, mon[3])
        hidden = self._hidden_rect(hwnd, edge, mon, docked, inset)

        m = Managed(hwnd, edge, mon, docked, hidden, orig=orig, inset=inset)
        self.managed[hwnd] = m
        self._apply_taskbar_for_window(hwnd)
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
            m.await_enter = False
            m.sticky = False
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
        self._strip_color_overrides.pop(hwnd, None)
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
            t = self._strip_thickness(self._proc_of(m.hwnd))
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

    def _strip_detached(self, m=None):
        """True when the strip no longer follows the window span (custom strip
        length + align start / center / end / custom on that edge).  In that
        mode the strip and the window are not necessarily parallel, so there is
        no edge-to-window corridor any more; the window instead stays open
        until the cursor has reached it once (see _reveal / _on_timer)."""
        cfg = self._cfg["dock"]
        if m is not None:
            proc = self._proc_of(m.hwnd)
            if self._strip_len_mode(proc) != "custom":
                return False
            return self._edge_pos(m.edge, proc)["align"] != "window"
        if cfg.get("strip_length_mode", "custom") != "custom":
            return False
        ep = cfg.get("edge_pos")
        if isinstance(ep, dict) and ep:
            return any(self._edge_pos(e)["align"] != "window" for e in EDGE_NAMES)
        return cfg.get("strip_align", "window") != "window"

    def _edge_pos(self, edge, proc=""):
        """Per-edge strip position / length (falls back to the legacy global
        strip_align / strip_offset / strip_length when the edge is not set;
        per-app styles in dock.app_styles[proc].edge_pos override the global
        edge values for that application)."""
        cfg = self._cfg["dock"]
        ep = cfg.get("edge_pos")
        e = ep.get(edge) if isinstance(ep, dict) else None
        if not isinstance(e, dict):
            e = {}
        al = e.get("align", cfg.get("strip_align", "window"))
        if al not in ("window", "start", "center", "end", "custom"):
            al = "window"
        try:
            off = max(0, min(8000, int(e.get("offset", cfg.get("strip_offset", 0)))))
        except (TypeError, ValueError):
            off = 0
        try:
            ln = max(40, min(3000, int(e.get("length", cfg.get("strip_length", 200)))))
        except (TypeError, ValueError):
            ln = 200
        if proc:
            sep = self._app_style(proc).get("edge_pos")
            ae = sep.get(edge) if isinstance(sep, dict) else None
            if isinstance(ae, dict):
                a2 = ae.get("align", al)
                if a2 in ("window", "start", "center", "end", "custom"):
                    al = a2
                try:
                    off = max(0, min(8000, int(ae.get("offset", off))))
                except (TypeError, ValueError):
                    pass
                try:
                    ln = max(40, min(3000, int(ae.get("length", ln))))
                except (TypeError, ValueError):
                    pass
        return {"align": al, "offset": off, "length": ln}

    # ------------------------------------------------------------ per-app style
    def _app_style(self, proc):
        """Per-app strip style dict from dock.app_styles (or {})."""
        key = (proc or "").lower()
        if not key:
            return {}
        styles = self._cfg["dock"].get("app_styles")
        st = styles.get(key) if isinstance(styles, dict) else None
        return st if isinstance(st, dict) else {}

    def _proc_of(self, hwnd):
        try:
            proc, _ = W.get_process(hwnd)
            return (proc or "").lower()
        except Exception:
            return ""

    def _strip_thickness(self, proc=""):
        d = self._cfg["dock"]
        st = self._app_style(proc)
        try:
            return max(4, min(40, int(st.get("visible_pixels", d.get("visible_pixels", 8)))))
        except (TypeError, ValueError):
            return 8

    def _strip_opacity(self, proc=""):
        d = self._cfg["dock"]
        st = self._app_style(proc)
        try:
            return max(10, min(100, int(st.get("strip_opacity", d.get("strip_opacity", 95)))))
        except (TypeError, ValueError):
            return 95

    def _strip_len_mode(self, proc=""):
        d = self._cfg["dock"]
        st = self._app_style(proc)
        mode = st.get("strip_length_mode", d.get("strip_length_mode", "custom"))
        return mode if mode in ("custom", "full", "window", "none") else "custom"

    # ------------------------------------------------------------ taskbar hiding
    def _hide_taskbar_procs(self):
        styles = self._cfg["dock"].get("app_styles")
        out = set()
        if isinstance(styles, dict):
            for p, st in styles.items():
                if isinstance(st, dict) and st.get("hide_taskbar"):
                    out.add(str(p).lower())
        return out

    def _set_taskbar_hidden(self, hwnd, hide):
        """Add / remove the taskbar button of a window by toggling WS_EX_TOOLWINDOW.

        Returns True when the window's ex-style was changed."""
        try:
            if not hwnd or not W.user32.IsWindow(hwnd):
                return False
            ex = int(W.user32.GetWindowLongW(hwnd, W.GWL_EXSTYLE))
        except Exception:
            return False
        if hide:
            if hwnd in self._taskbar_hidden:
                return False
            # never touch real tool windows / click-through helper windows / owned dialogs
            if (ex & W.WS_EX_TOOLWINDOW) or (ex & W.WS_EX_NOACTIVATE):
                return False
            if W.user32.GetWindow(hwnd, W.GW_OWNER):
                return False
            self._taskbar_hidden[hwnd] = ex
            new_ex = (ex | W.WS_EX_TOOLWINDOW) & ~W.WS_EX_APPWINDOW
        else:
            if hwnd not in self._taskbar_hidden:
                return False
            orig = self._taskbar_hidden.pop(hwnd)
            new_ex = ex & ~W.WS_EX_TOOLWINDOW
            if orig & W.WS_EX_APPWINDOW:
                new_ex |= W.WS_EX_APPWINDOW
        try:
            was_visible = bool(W.user32.IsWindowVisible(hwnd))
            was_iconic = bool(W.user32.IsIconic(hwnd))
            was_fg = W.get_foreground() == hwnd
            # the shell only re-evaluates the taskbar button when the window is
            # hidden and shown again; use SW_SHOWNOACTIVATE so focus is not stolen
            # (minimized windows are shown minimized again so their state is kept)
            if was_visible:
                W.user32.ShowWindow(hwnd, W.SW_HIDE)
            W.user32.SetWindowLongW(hwnd, W.GWL_EXSTYLE, int(new_ex))
            if was_visible:
                W.user32.ShowWindow(
                    hwnd, W.SW_SHOWMINNOACTIVE if was_iconic else W.SW_SHOWNOACTIVATE
                )
            W.user32.SetWindowPos(
                hwnd, None, 0, 0, 0, 0,
                W.SWP_NOMOVE | W.SWP_NOSIZE | W.SWP_NOZORDER
                | W.SWP_NOACTIVATE | W.SWP_FRAMECHANGED,
            )
            if was_fg and was_visible and not was_iconic:
                W.activate_window(hwnd)
            return True
        except Exception as e:
            self._log("taskbar exstyle error: %r" % (e,))
            return False

    def _apply_taskbar_for_window(self, hwnd):
        """Hide the taskbar button of one window if its process is configured."""
        if not hwnd or hwnd == self.hwnd:
            return
        procs = self._hide_taskbar_procs()
        if not procs:
            return
        try:
            if not W.user32.IsWindow(hwnd) or not W.user32.IsWindowVisible(hwnd):
                return
            if W.user32.GetAncestor(hwnd, W.GA_ROOT) != hwnd:
                return
            if W.get_class(hwnd) in BANNED_CLASSES:
                return
            proc, _ = W.get_process(hwnd)
            if (proc or "").lower() in procs and hwnd not in self._taskbar_hidden:
                if self._set_taskbar_hidden(hwnd, True):
                    self._log("taskbar hidden: 0x%X %s" % (hwnd, proc))
                else:
                    self._log_taskbar_skip(hwnd, proc)
        except Exception:
            pass

    def _log_taskbar_skip(self, hwnd, proc):
        if hwnd in self._taskbar_warned:
            return
        self._taskbar_warned.add(hwnd)
        try:
            ex = int(W.user32.GetWindowLongW(hwnd, W.GWL_EXSTYLE))
            self._log(
                "taskbar hide skipped: 0x%X %s ex=%s owned=%s" % (
                    hwnd, proc, hex(ex), bool(W.user32.GetWindow(hwnd, W.GW_OWNER)),
                )
            )
        except Exception:
            pass

    def _sync_taskbar_hidden(self):
        """Apply / restore taskbar hiding for every window after a config change."""
        procs = self._hide_taskbar_procs()
        # restore windows whose app no longer asks for hiding
        for hwnd in list(self._taskbar_hidden):
            try:
                if not W.user32.IsWindow(hwnd):
                    self._taskbar_hidden.pop(hwnd, None)
                    continue
                proc = self._proc_of(hwnd)
                if proc not in procs:
                    if self._set_taskbar_hidden(hwnd, False):
                        self._log("taskbar restored: 0x%X %s" % (hwnd, proc))
            except Exception:
                pass
        if not procs:
            return
        for hwnd in W.enum_windows():
            try:
                if not hwnd or hwnd == self.hwnd:
                    continue
                if not W.user32.IsWindow(hwnd) or not W.user32.IsWindowVisible(hwnd):
                    continue
                if W.user32.GetAncestor(hwnd, W.GA_ROOT) != hwnd:
                    continue
                if W.get_class(hwnd) in BANNED_CLASSES:
                    continue
                proc = self._proc_of(hwnd)
                if proc in procs and hwnd not in self._taskbar_hidden:
                    if self._set_taskbar_hidden(hwnd, True):
                        self._log("taskbar hidden: 0x%X %s" % (hwnd, proc))
                    else:
                        self._log_taskbar_skip(hwnd, proc)
            except Exception:
                continue

    def _maintain_taskbar(self):
        """Pick up windows of hide-taskbar apps that appeared after the config change."""
        if not self._hide_taskbar_procs():
            return
        self._sync_taskbar_hidden()

    def _gap_rect(self, m):
        """Keep-position mode: the empty strip between the screen edge and the
        revealed window.

        The gap is NOT part of the window any more: once the cursor has reached
        the window, moving off the window (even into this gap) collapses it.
        The gap is only used as a waiting corridor while a window is opening
        away from the cursor (``await_enter``), so the cursor can travel from
        the edge strip to the window without it collapsing on the way.  Only
        the window's own span along the edge is included (not the whole screen
        height).

        When the strip is detached from the window span (_strip_detached) there
        is no corridor between the strip and the window, so it returns None."""
        if not self._cfg["dock"].get("keep_position", True):
            return None
        if self._strip_detached(m):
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

    def _in_hover(self, m, r, cx, cy, allow_gap=False):
        """True when the cursor is over the window rect.  ``allow_gap`` also
        accepts the edge-to-window corridor, but only while the window is
        still waiting for the cursor to reach it (``await_enter``)."""
        if r is not None and W.point_in_rect(cx, cy, W.inflate(r, 8)):
            return True
        if not allow_gap:
            return False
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

    def _reveal(self, m, reason="reveal", user=False):
        hwnd = m.hwnd
        if W.user32.IsIconic(hwnd):
            # restore a minimized window (e.g. after "Show Desktop") without activating it
            W.user32.ShowWindow(hwnd, W.SW_SHOWNOACTIVATE)
            W.set_pos(hwnd, m.hidden[0], m.hidden[1])
        if user:
            # explicitly asked for (taskbar click / alt-tab): bring it to the
            # front and keep it open until the cursor reaches it or the user
            # switches to another window
            if W.get_foreground() != hwnd:
                W.activate_window(hwnd)
            else:
                W.raise_window(hwnd)
        elif W.get_foreground() != hwnd:
            # make sure the revealed window is not hidden behind another app
            # or behind the desktop's WorkerW after "Show Desktop"
            W.raise_window(hwnd)
        # When the window opens away from the cursor (strip at the screen edge
        # with "展开时回到停靠前的位置" keeping the window further inside, or a
        # detached strip), wait until the cursor has reached the window once.
        # After that, only the window itself keeps it open: leaving the window
        # - even into the gap between the edge and the window - hides it.
        cx, cy = W.cursor_pos()
        # measure against the docked rect: at reveal time the window may still
        # be collapsed off-screen behind the edge
        r = m.docked
        m.await_enter = (not user) and not (r is not None and W.point_in_rect(cx, cy, W.inflate(r, 8)))
        m.sticky = bool(user)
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
                m.await_enter = False
                m.sticky = True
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
                        # cursor came back while sliding out -> bring it back.
                        # Only the window's own (docked) area counts: the window
                        # sliding across the gap towards the edge must not
                        # re-open itself just because it passes under the cursor.
                        if self._in_hover(m, m.docked, cx, cy):
                            self._reveal(m, "reveal by hover")
                    continue
                if m.state == "visible":
                    if not cfg.get("enabled", True):
                        continue
                    if W.user32.IsIconic(hwnd) or W.user32.IsZoomed(hwnd):
                        m.wait_valid = False
                        m.sticky = False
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
                    on_window = self._in_hover(m, r, cx, cy)
                    if m.sticky:
                        # revealed on purpose (taskbar click / alt-tab): keep it
                        # open until the cursor reaches the window, then fall
                        # back to the normal "only the window keeps it open" rule
                        if on_window:
                            m.sticky = False
                            self._log("sticky done: 0x%X" % hwnd)
                        keep_open = True
                    elif m.await_enter:
                        # Window opened away from the cursor: wait until the
                        # cursor reaches the window itself.  With a detached
                        # strip there is no gap and it simply waits; with the
                        # keep-position gap the cursor may travel through that
                        # gap, but once it leaves the gap without touching the
                        # window (or leaves the window after touching it) the
                        # window hides - the gap is not part of the window.
                        if on_window:
                            m.await_enter = False
                            self._log("await enter done: 0x%X" % hwnd)
                            keep_open = True
                        elif self._strip_detached(m):
                            keep_open = True
                        else:
                            keep_open = self._in_hover(m, r, cx, cy, allow_gap=True)
                    else:
                        keep_open = on_window
                    if keep_open:
                        # auto-hide purely follows the mouse: a focused window also
                        # slides away once the cursor leaves it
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

        self._update_drag_monitor()

        if now - self._last_pin_check > 0.5:
            self._last_pin_check = now
            self._maintain_pinned()
        if now - self._last_taskbar_check > 1.0:
            self._last_taskbar_check = now
            try:
                self._maintain_taskbar()
            except Exception as e:
                self._log("taskbar maintain error: %r" % (e,))

        want = 15 if animating else 50
        if want != self._timer_interval:
            self._set_timer(want)

    # ------------------------------------------------------------ drag magnet preview
    def _start_drag_monitor(self, hwnd):
        """A window started being moved / resized: while the drag is near a
        dock edge, show the magnet distance preview on screen."""
        dock = self._cfg["dock"]
        if not self._cfg.get("enabled", True) or not dock.get("auto_dock_drag"):
            return
        if not hwnd or not self._eligible(hwnd):
            return
        self._drag_mon = {"hwnd": hwnd, "near": False, "px": -1, "guard": -1}

    def _stop_drag_monitor(self):
        mon = self._drag_mon
        self._drag_mon = None
        if mon and mon.get("near"):
            self.bridge.dragMagnet.emit(0, 0)
            self._log("drag magnet hide")

    def _update_drag_monitor(self):
        mon = self._drag_mon
        if not mon:
            return
        cfg = self._cfg
        dock = cfg["dock"]
        if not cfg.get("enabled", True) or not dock.get("auto_dock_drag"):
            self._stop_drag_monitor()
            return
        hwnd = mon["hwnd"]
        if not W.user32.IsWindow(hwnd):
            self._stop_drag_monitor()
            return
        mon_rect = W.get_monitor_rect(hwnd)
        if not mon_rect:
            return
        dpi = W.get_dpi(hwnd)
        magnet_px = int(dock.get("magnet_distance", 40))
        guard_px = int(dock.get("snap_guard", 6))
        magnet = int(magnet_px * dpi / 96)
        guard = int(guard_px * dpi / 96)
        cx, cy = W.cursor_pos()
        cdist = {
            "left": cx - mon_rect[0],
            "right": mon_rect[2] - 1 - cx,
            "top": cy - mon_rect[1],
            "bottom": mon_rect[3] - 1 - cy,
        }
        # Show the preview only when the CURSOR is close to an enabled edge:
        # within twice the magnet distance from the screen border. Moving a
        # window around the desktop no longer triggers the preview unless the
        # mouse itself gets that close to an edge.
        reach = magnet * 2
        edges = dock["edges"]
        near = False
        for e in ("left", "right", "top", "bottom"):
            if not edges.get(e, True):
                continue
            if 0 <= cdist[e] <= reach:
                near = True
                break
        if near:
            if (not mon["near"]) or mon["px"] != magnet_px or mon["guard"] != guard_px:
                mon["near"] = True
                mon["px"] = magnet_px
                mon["guard"] = guard_px
                self.bridge.dragMagnet.emit(magnet_px, guard_px)
                self._log("drag magnet preview: px=%d guard=%d" % (magnet_px, guard_px))
        elif mon["near"]:
            mon["near"] = False
            self.bridge.dragMagnet.emit(0, 0)
            self._log("drag magnet hide")

    def _set_timer(self, ms):
        if self._timer_interval == ms:
            return
        if self._timer_interval:
            W.user32.KillTimer(self.hwnd, 1)
        W.user32.SetTimer(self.hwnd, 1, ms, None)
        self._timer_interval = ms

    # ------------------------------------------------------------ events
    def _cursor_on_taskbar(self):
        """True when the cursor is over the taskbar or its thumbnail flyout."""
        try:
            cx, cy = W.cursor_pos()
            h = W.window_from_point(cx, cy)
            if not h:
                return False
            cls = W.get_class(h)
            if cls in ("Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
                return True
            if cls in ("TaskListThumbnailWnd", "XamlExplorerHostIslandWindow",
                       "Windows.UI.Core.CoreWindow", "ForegroundStaging"):
                proc, _ = W.get_process(h)
                return (proc or "").lower() == "explorer.exe"
        except Exception:
            pass
        return False

    def _fg_was_user_activated(self, prev_fg, hwnd):
        """True when a collapsed window became foreground because the user asked
        for it (taskbar click / thumbnail preview / alt-tab) rather than because
        Windows handed it the foreground after another window was minimized or
        closed (the next window in z-order is often our collapsed docked one)."""
        if not prev_fg or prev_fg == hwnd:
            return self._cursor_on_taskbar()
        try:
            if not W.user32.IsWindow(prev_fg) or not W.user32.IsWindowVisible(prev_fg):
                return self._cursor_on_taskbar()
            if W.user32.IsIconic(prev_fg) or W.is_cloaked(prev_fg):
                # the previous foreground window was just minimized (or hidden)
                return False
            if W.get_class(prev_fg) in ("Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
                # taskbar itself held the focus for a moment
                return True
        except Exception:
            return False
        t = self._destroyed_at.get(prev_fg)
        if t is not None and (time.perf_counter() - t) < 0.8:
            # the previous foreground window was just closed
            return False
        return True

    def _on_dock_event(self, evt, hwnd):
        if evt == W.EVENT_SYSTEM_MOVESIZESTART:
            self._start_drag_monitor(hwnd)
            if hwnd in self.managed:
                self._on_drag_start(hwnd)
        elif evt == W.EVENT_SYSTEM_MOVESIZEEND:
            self._stop_drag_monitor()
            info = self._drag.pop(hwnd, None)
            if hwnd in self.managed:
                self._finish_drag_docked(hwnd, info or {"edge": self.managed[hwnd].edge, "rect": None})
            elif self._cfg.get("enabled", True) and self._cfg["dock"].get("auto_dock_drag"):
                self._try_dock_after_drag(hwnd)
        elif evt == W.EVENT_SYSTEM_FOREGROUND:
            # the window that had focus before this change (skip duplicates of hwnd)
            prev_fg = 0
            for h in self._fg_hist:
                if h != hwnd:
                    prev_fg = h
                    break
            if not prev_fg and self.last_fg != hwnd:
                prev_fg = self.last_fg
            if hwnd and hwnd != self.hwnd and W.get_class(hwnd) != "MarginTabStripWnd":
                if hwnd in self._fg_hist:
                    self._fg_hist.remove(hwnd)
                self._fg_hist.insert(0, hwnd)
                del self._fg_hist[6:]
            if hwnd and hwnd != self.hwnd and W.get_pid(hwnd) != os.getpid():
                self.last_fg = hwnd
                self._apply_taskbar_for_window(hwnd)
            m = self.managed.get(hwnd)
            # ignore stale / duplicate foreground events (Windows sometimes reports
            # a window that is not really the foreground window)
            if m and hwnd == W.get_foreground() and self._cfg.get("enabled", True):
                if m.state in ("hidden", "hiding"):
                    if self._fg_was_user_activated(prev_fg, hwnd):
                        # the user asked for this window (taskbar click / alt-tab):
                        # pop it out, bring it to the front and keep it open
                        self._reveal(m, "reveal by focus", user=True)
                    else:
                        # Windows handed the foreground to our collapsed window
                        # as a side effect of minimizing / closing another
                        # window: do not pop it out, give the focus back
                        self._log("focus fallback ignored: 0x%X (prev=0x%X)" % (hwnd, prev_fg or 0))
                        self._release_focus(m)
                else:
                    m.sticky = False
            # switching to another window ends a sticky (taskbar-activated) reveal
            for om in self.managed.values():
                if om.hwnd != hwnd and om.sticky:
                    om.sticky = False
            self._on_foreground_pin(hwnd)
            self._on_foreground_dock(hwnd)
        elif evt == W.EVENT_OBJECT_DESTROY:
            changed = False
            if hwnd:
                self._destroyed_at[hwnd] = time.perf_counter()
                if len(self._destroyed_at) > 64:
                    now = time.perf_counter()
                    for k in [k for k, t in self._destroyed_at.items() if now - t > 3.0]:
                        self._destroyed_at.pop(k, None)
            self._taskbar_hidden.pop(hwnd, None)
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
            m.sticky = False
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

    def _move_managed_edge(self, hwnd, m, edge, hud_prefix="已切换到"):
        """Move an already-docked window to another edge.  Handles minimized
        windows (restores them first) and windows that are currently collapsed
        off-screen, so switching the edge in the desktop overlay always ends
        with the window really docked on the new edge."""
        if not self._cfg["dock"]["edges"].get(edge, True):
            return False
        old_edge = m.edge
        orig = m.orig
        mon = m.mon
        self._remove_managed(hwnd, restore=False)
        if self._dock(hwnd, edge, orig=orig, hud_prefix=hud_prefix, mon=mon):
            return True
        # never leave the window orphaned: try the old edge again
        self._log("move edge failed: 0x%X %s -> %s" % (hwnd, old_edge, edge))
        try:
            self._dock(hwnd, old_edge, orig=orig, hud_prefix=hud_prefix, mon=mon)
        except Exception:
            pass
        return False

    def _redock_in_place(self, m, edge, r, mon):
        """Adopt a new window rect for an already docked window (no animation,
        no focus change, same edge / strip)."""
        keep = bool(self._cfg["dock"].get("keep_position", True))
        w = r[2] - r[0]
        h = r[3] - r[1]
        if keep:
            docked = (r[0], r[1], r[2], r[3])
        elif edge == "left":
            docked = (mon[0], r[1], mon[0] + w, r[3])
        elif edge == "right":
            docked = (mon[2] - w, r[1], mon[2], r[3])
        elif edge == "top":
            docked = (r[0], mon[1], r[2], mon[1] + h)
        else:
            docked = (r[0], mon[3] - h, r[2], mon[3])
        inset = self._calc_inset(m.hwnd, r)
        hidden = self._hidden_rect(m.hwnd, edge, mon, docked, inset)
        m.edge = edge
        m.mon = mon
        m.docked = docked
        m.hidden = hidden
        m.orig = r
        m.inset = inset
        m.state = "visible"
        m.anim_from = docked
        m.anim_to = docked
        m.anim_hidden = False
        m.wait_valid = False
        m.await_enter = False
        m.sticky = False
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

    def _auto_dock_window(self, hwnd, edge, allow_iconic=False):
        """Dock a single window for the auto-dock feature (restores maximized windows first)."""
        if not self._cfg.get("enabled", True):
            return False
        if not self._cfg["dock"]["edges"].get(edge, True):
            return False
        if hwnd in self.managed:
            return False
        if W.user32.IsIconic(hwnd):
            if not allow_iconic:
                return False
            W.user32.ShowWindow(hwnd, W.SW_RESTORE)
            time.sleep(0.08)
        if not self._eligible(hwnd):
            return False
        if W.user32.IsZoomed(hwnd):
            W.user32.ShowWindow(hwnd, W.SW_RESTORE)
            time.sleep(0.05)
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
                if self._move_managed_edge(hwnd, m, edge):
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
    def _strip_rect_geom(self, edge, mon, docked, inset, proc):
        """Strip rect (x, y, w, h) for an edge / monitor / docked rect, or None
        when the strip is hidden (length mode "none")."""
        t = self._strip_thickness(proc)
        mode = self._strip_len_mode(proc)
        if mode == "none":
            return None
        d = docked
        if edge in ("left", "right"):
            full_a, full_b = mon[1], mon[3]
            # visible window span along the edge (without invisible DWM borders)
            win_a, win_b = d[1] + inset[1], d[3] + inset[3]
            x = mon[0] if edge == "left" else mon[2] - t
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
        else:  # custom: each edge has its own length / alignment / offset
            ep = self._edge_pos(edge, proc)
            L = min(max(20, int(ep["length"])), full_span)
            align = ep["align"]
            if align == "start":
                # 靠上 (left/right edge) / 靠左 (top/bottom edge)
                start = full_a
            elif align == "center":
                # centred on the whole screen edge
                start = full_a + (full_span - L) // 2
            elif align == "end":
                # 靠下 / 靠右
                start = full_b - L
            elif align == "custom":
                # free position: px from the top (left/right edges) / left (top/bottom edges)
                off = int(ep["offset"])
                start = full_a + max(0, off)
            else:
                # follow the docked window: centred on the window's own span
                start = win_a + (win_span - L) // 2
            start = max(full_a, min(start, full_b - L))
        if vertical:
            return (x, start, t, L)
        y = mon[1] if edge == "top" else mon[3] - t
        return (start, y, L, t)

    def _strip_rect(self, m):
        """Return (x, y, w, h) of the edge strip, or None when the strip is hidden."""
        return self._strip_rect_geom(m.edge, m.mon, m.docked, m.inset, self._proc_of(m.hwnd))

    def _hidden_rect(self, hwnd, edge, mon, docked, inset):
        """Off-screen collapsed position for a docked rect.

        The window slides out of the strip diagonally along the line that joins
        the strip centre to the window centre: when hidden, the window sits
        fully off-screen on the extension of that line behind the strip, so
        the reveal travels straight from the strip towards the middle of the
        window (the two middle-distance corners of the window flank that
        line).  A strip aligned with the window gives the plain perpendicular
        slide as before."""
        w = docked[2] - docked[0]
        h = docked[3] - docked[1]
        cx = docked[0] + w / 2.0
        cy = docked[1] + h / 2.0
        rect = self._strip_rect_geom(edge, mon, docked, inset, self._proc_of(hwnd))
        if edge in ("left", "right"):
            if rect is None:
                hy = docked[1]
            else:
                sx = rect[0] + rect[2] / 2.0
                sy = rect[1] + rect[3] / 2.0
                # off-screen centre along the dock axis (window just fully outside)
                out_c = (mon[0] - w / 2.0) if edge == "left" else (mon[2] + w / 2.0)
                if abs(sx - cx) > 1e-6:
                    t = (out_c - cx) / (sx - cx)
                    hy = int(round(cy + t * (sy - cy) - h / 2.0))
                else:
                    hy = int(round(sy - h / 2.0))
            if edge == "left":
                return (mon[0] - w, hy, mon[0], hy + h)
            return (mon[2], hy, mon[2] + w, hy + h)
        if rect is None:
            hx = docked[0]
        else:
            sx = rect[0] + rect[2] / 2.0
            sy = rect[1] + rect[3] / 2.0
            out_c = (mon[1] - h / 2.0) if edge == "top" else (mon[3] + h / 2.0)
            if abs(sy - cy) > 1e-6:
                t = (out_c - cy) / (sy - cy)
                hx = int(round(cx + t * (sx - cx) - w / 2.0))
            else:
                hx = int(round(sx - w / 2.0))
        if edge == "top":
            return (hx, mon[1] - h, hx + w, mon[1])
        return (hx, mon[3], hx + w, mon[3] + h)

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
        m.strip_color = self._resolve_strip_color(m.hwnd)
        x, y, w, h = rect
        opacity = self._strip_opacity(self._proc_of(m.hwnd))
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

    def _resolve_strip_color(self, hwnd):
        """Strip colour for a window: colour restored from the previous version
        -> per-app setting (fixed colour or "auto") -> global mode ("fixed" or
        "auto" = soft colour from the app icon's dominant colour) -> default
        strip colour."""
        ov = self._strip_color_overrides.get(hwnd)
        if isinstance(ov, str) and colorutil.is_hex_color(ov):
            return ov.upper()
        d = self._cfg["dock"]
        default = str(d.get("strip_color", "#29F1FF") or "#29F1FF").upper()
        try:
            proc, exe = W.get_process(hwnd)
        except Exception:
            proc, exe = "", ""
        key = (proc or "").lower()
        ac = d.get("app_colors") or {}
        val = ac.get(key) if key else None
        if isinstance(val, str):
            v = val.strip()
            if v.lower() == "auto":
                return self._icon_strip_color(hwnd, proc, exe) or default
            if colorutil.is_hex_color(v):
                return v.upper()
        if d.get("strip_color_mode", "fixed") == "auto":
            return self._icon_strip_color(hwnd, proc, exe) or default
        return default

    def _icon_strip_color(self, hwnd, proc="", exe=""):
        """Soft colour derived from the window's icon (cached per process)."""
        key = (proc or exe or "").lower()
        if not key:
            return None
        if key in self._icon_color_cache:
            return self._icon_color_cache[key]
        col = None
        try:
            pix = W.window_icon_pixels(hwnd, exe or "", 32)
            if pix:
                w, h, data = pix
                col = colorutil.icon_strip_color(data, w, h)
        except Exception:
            col = None
        self._icon_color_cache[key] = col
        return col

    def _brush_for(self, color):
        key = str(color or "").upper()
        if not colorutil.is_hex_color(key):
            key = str(self._cfg["dock"].get("strip_color", "#29F1FF") or "#29F1FF").upper()
        b = self._strip_brushes.get(key)
        if b:
            return b
        try:
            b = W.gdi32.CreateSolidBrush(W.colorref(key))
        except Exception:
            b = 0
        if b:
            self._strip_brushes[key] = b
            return b
        return self._strip_brush

    def _strip_owner(self, strip_hwnd):
        for m in self.managed.values():
            if m.strip == strip_hwnd:
                return m
        return None

    def _update_strip_style(self):
        # colours may have changed: drop cached brushes / icon colours
        for b in list(self._strip_brushes.values()):
            try:
                W.gdi32.DeleteObject(b)
            except Exception:
                pass
        self._strip_brushes.clear()
        self._icon_color_cache.clear()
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
                    m = self._strip_owner(hwnd)
                    brush = self._brush_for(m.strip_color if m is not None else None)
                    if brush:
                        W.user32.FillRect(hdc, ctypes.byref(rc), brush)
                    W.user32.EndPaint(hwnd, ctypes.byref(ps))
                return 0
        except Exception:
            pass
        return W.user32.DefWindowProcW(hwnd, msg, wp, lp)

    # ------------------------------------------------------------ docked state
    def _snapshot_now(self):
        """Snapshot of all docked windows: pid / process / edge / docked rect /
        original rect / hidden state / strip colour."""
        pairs = []
        for _ in range(5):
            try:
                pairs = list(self.managed.items())
                break
            except RuntimeError:
                time.sleep(0.01)
        items = []
        for hwnd, m in pairs:
            try:
                if not W.user32.IsWindow(hwnd):
                    continue
                proc, exe = W.get_process(hwnd)
                try:
                    pid = int(W.get_pid(hwnd))
                except Exception:
                    pid = 0
                try:
                    color = self._resolve_strip_color(hwnd)
                except Exception:
                    color = None
                items.append(
                    {
                        "pid": pid,
                        "process": proc,
                        "exe": exe,
                        "title": W.get_title(hwnd) or proc,
                        "edge": m.edge,
                        "docked": [int(v) for v in m.docked],
                        "orig": [int(v) for v in m.orig] if m.orig else None,
                        "hidden": bool(m.state in ("hidden", "hiding")),
                        "color": color,
                    }
                )
            except Exception as e:
                self._log("snapshot item error: %r" % (e,))
        return items

    def _find_window_for_item(self, item):
        """Find the top-level window matching a snapshot entry (same pid, or
        same exe / process name; title preferred when several match)."""
        try:
            pid = int(item.get("pid") or 0)
        except Exception:
            pid = 0
        proc = str(item.get("process") or "").lower()
        exe = str(item.get("exe") or "").lower()
        title = str(item.get("title") or "").lower()
        cands = []
        try:
            hwnds = W.enum_windows()
        except Exception:
            hwnds = []
        for h in hwnds:
            try:
                if not h or h == self.hwnd or not W.user32.IsWindow(h) or not W.user32.IsWindowVisible(h):
                    continue
                if W.user32.GetAncestor(h, W.GA_ROOT) != h:
                    continue
                if W.get_class(h) in BANNED_CLASSES:
                    continue
                if pid and int(W.get_pid(h)) == pid:
                    cands.append((0, h))
                    continue
                p2, e2 = W.get_process(h)
                if exe and e2 and e2.lower() == exe:
                    cands.append((1, h))
                elif proc and p2 and p2.lower() == proc:
                    cands.append((2, h))
            except Exception:
                continue
        if not cands:
            return 0
        cands.sort(
            key=lambda t: (
                t[0],
                0 if (title and (W.get_title(t[1]) or "").lower() == title) else 1,
            )
        )
        return cands[0][1]

    def _restore_one(self, item):
        """Re-dock one window from a snapshot (after an in-app update)."""
        if not isinstance(item, dict):
            return False
        edge = str(item.get("edge") or "")
        if edge not in EDGE_NAMES:
            return False
        if not self._cfg.get("enabled", True):
            return False
        if not self._cfg["dock"]["edges"].get(edge, True):
            return False
        hwnd = self._find_window_for_item(item)
        if not hwnd:
            return False
        if hwnd in self.managed:
            self._remove_managed(hwnd, restore=False)
        if W.user32.IsIconic(hwnd) or W.user32.IsZoomed(hwnd):
            W.user32.ShowWindow(hwnd, W.SW_RESTORE)
        docked = item.get("docked")
        if isinstance(docked, (list, tuple)) and len(docked) == 4:
            try:
                x0, y0, x1, y1 = (int(v) for v in docked)
                if (x1 - x0) >= 100 and (y1 - y0) >= 100:
                    W.set_window_rect(hwnd, (x0, y0, x1, y1))
            except Exception:
                pass
        orig_t = None
        orig = item.get("orig")
        if isinstance(orig, (list, tuple)) and len(orig) == 4:
            try:
                orig_t = tuple(int(v) for v in orig)
            except Exception:
                orig_t = None
        color = item.get("color")
        if isinstance(color, str) and colorutil.is_hex_color(color):
            self._strip_color_overrides[hwnd] = color.upper()
        if not self._dock(hwnd, edge, orig=orig_t, hud_prefix="已恢复停靠到"):
            self._strip_color_overrides.pop(hwnd, None)
            return False
        m = self.managed.get(hwnd)
        if m is not None and item.get("hidden"):
            # restore straight into the collapsed state with its strip
            W.set_pos(hwnd, m.hidden[0], m.hidden[1])
            m.state = "hidden"
            m.anim_hidden = True
            m.anim_from = (m.hidden[0], m.hidden[1])
            m.anim_to = (m.hidden[0], m.hidden[1])
            m.await_enter = False
            self._show_strip(m)
            self._emit_docked()
        return True

    def _restore_pending(self):
        with self._lock:
            items = self._restore_queue
            self._restore_queue = []
        if not items:
            return
        n = 0
        for it in items:
            try:
                if self._restore_one(it):
                    n += 1
            except Exception as e:
                self._log("restore docked error: %r" % (e,))
        self._emit_docked()
        self._log("restore docked: %d/%d" % (n, len(items)))
        if n:
            self.bridge.hud.emit("已恢复 %d 个已停靠窗口" % n)

    def _undock_all_now(self):
        for hwnd in list(self.managed):
            try:
                self._remove_managed(hwnd, restore=True)
            except Exception:
                pass
        self._emit_docked()
        self._log("undock all")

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
