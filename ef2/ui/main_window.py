"""Main Fluent window, tray icon and bridge wiring for MarginTab."""

import json
import os
import sys
import threading
import time
import webbrowser

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QSystemTrayIcon, QMenu, QWidget, QSizePolicy, QProgressDialog
from qfluentwidgets import (
    FluentWindow, NavigationItemPosition, NavigationToolButton, FluentIcon as FIF,
    InfoBar, InfoBarPosition, Theme, setTheme, setThemeColor, ToolTipFilter, isDarkTheme,
)

from .. import __version__ as APP_VERSION
from .. import config as C
from .. import updater
from .widgets import make_app_icon, HudToast, MagnetPreview, OnboardingDialog, UpdateDialog
from .pages import DockPage, HotkeysPage, PinPage, SettingsPage

_THEMES = {"auto": Theme.AUTO, "light": Theme.LIGHT, "dark": Theme.DARK}
# neutral accent so switches / checkboxes / primary buttons are not blue
_ACCENT = QColor("#808080")
_TITLE_LEFT = 16


class ThemeNavButton(NavigationToolButton):
    """Sidebar icon button: one click switches to light, next click back to dark."""

    def __init__(self, parent=None):
        super().__init__(FIF.BRIGHTNESS, parent)
        self._dark = False
        self.setToolTip("切换主题")
        try:
            self.installEventFilter(ToolTipFilter(self, 500))
        except Exception:
            pass
        self.clicked.connect(self._toggle)

    def set_theme_key(self, key):
        if key in ("light", "dark"):
            dark = key == "dark"
        else:
            dark = bool(isDarkTheme())
        self._dark = dark
        self.setIcon(FIF.QUIET_HOURS if dark else FIF.BRIGHTNESS)
        self.setToolTip("切换主题：当前深色，点击变为浅色" if dark else "切换主题：当前浅色，点击变为深色")

    def _toggle(self, *_):
        win = self.window()
        if hasattr(win, "update_theme"):
            win.update_theme("light" if isDarkTheme() else "dark")


class MainWindow(FluentWindow):
    updateResult = Signal(object)

    def __init__(self, native, bridge):
        super().__init__()
        setThemeColor(_ACCENT)
        self.native = native
        self.bridge = bridge
        self.cfg = native.get_config()
        self.docked_items = []
        self.pinned_items = []
        self._tray_tip_shown = False
        self._quitting = False
        self._update_busy = False
        self._latest_update = None

        self.setWindowTitle("MarginTab")
        self.resize(1080, 740)
        self.setMinimumSize(960, 660)
        self.setWindowIcon(make_app_icon())
        try:
            self.navigationInterface.setExpandWidth(230)
        except Exception:
            pass

        self.dockPage = DockPage(self)
        self.pinPage = PinPage(self)
        self.hotkeysPage = HotkeysPage(self)
        self.settingsPage = SettingsPage(self)
        for _name, _page in (
            ("dockPage", self.dockPage),
            ("pinPage", self.pinPage), ("hotkeysPage", self.hotkeysPage),
            ("settingsPage", self.settingsPage),
        ):
            _page.setObjectName(_name)
        self.pages = [
            self.dockPage, self.pinPage,
            self.hotkeysPage, self.settingsPage,
        ]

        self.addSubInterface(self.dockPage, FIF.LAYOUT, "贴边隐藏")
        self.addSubInterface(self.pinPage, FIF.PIN, "置顶")
        self.addSubInterface(self.hotkeysPage, FIF.EDIT, "快捷键")
        self.addSubInterface(self.settingsPage, FIF.SETTING, "设置")

        try:
            self.navigationInterface.setReturnButtonVisible(False)
        except Exception:
            pass
        # move the "Close Navigation" menu button from top-left to bottom-left,
        # and keep a 48px spacer on top so nav items don't overlap the title bar
        try:
            panel = self.navigationInterface.panel
            panel.topLayout.removeWidget(panel.menuButton)
            spacer = QWidget(panel)
            spacer.setFixedHeight(43)
            spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            panel.topLayout.insertWidget(0, spacer, 0, Qt.AlignTop)
            panel.bottomLayout.insertWidget(0, panel.menuButton, 0, Qt.AlignBottom)
            panel.menuButton.show()
            self.themeBtn = ThemeNavButton(panel)
            panel.bottomLayout.insertWidget(0, self.themeBtn, 0, Qt.AlignBottom)
            self.themeBtn.show()
        except Exception:
            pass
        try:
            self.navigationInterface.setMinimumExpandWidth(900)
            self.navigationInterface.expand(useAni=False)
        except Exception:
            pass

        self.hud = HudToast()
        self.magnetPreview = MagnetPreview()
        self._init_tray()
        self._connect()
        self.refresh_pages()
        self.pinPage.set_pinned([])
        # check for a newer release a few seconds after startup (background)
        QTimer.singleShot(3500, lambda: self.check_updates(False))

    # ------------------------------------------------------------ tray
    def _init_tray(self):
        self.tray = QSystemTrayIcon(make_app_icon(), self)
        self._tray_menu = QMenu()
        self.act_open = self._tray_menu.addAction("打开设置")
        self.act_open.triggered.connect(self.open_settings)
        self.act_enable = self._tray_menu.addAction("启用贴边隐藏")
        self.act_enable.setCheckable(True)
        self.act_enable.setChecked(bool(self.cfg.get("enabled", True)))
        self.act_enable.triggered.connect(lambda checked: self.set_enabled(bool(checked)))
        self._tray_menu.addSeparator()
        self.act_showall = self._tray_menu.addAction("显示所有收起的窗口")
        self.act_showall.triggered.connect(lambda: self.native.show_all())
        self._tray_menu.addSeparator()
        self.act_quit = self._tray_menu.addAction("退出")
        self.act_quit.triggered.connect(self.quit_app)
        self.tray.setContextMenu(self._tray_menu)
        self.tray.setToolTip("MarginTab")
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _on_tray_activated(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.open_settings()

    def open_settings(self):
        self.show_and_raise()
        try:
            self.switchTo(self.settingsPage)
        except Exception:
            pass

    # ------------------------------------------------------------ bridge
    def _connect(self):
        b = self.bridge
        b.dockedChanged.connect(self._on_docked)
        b.pinnedChanged.connect(self._on_pinned)
        b.hotkeysChanged.connect(self._on_hotkeys)
        b.enabledChanged.connect(self._on_enabled)
        b.configChanged.connect(self._on_config_changed)
        b.toast.connect(self._on_toast)
        b.hud.connect(self.hud.show_message)
        b.dragMagnet.connect(self._on_drag_magnet)
        self.updateResult.connect(self._on_update_result)

    def _on_docked(self, items):
        self.docked_items = list(items)
        self._update_tooltip()

    def _on_pinned(self, items):
        self.pinned_items = list(items)
        self.pinPage.set_pinned(self.pinned_items)
        self._update_tooltip()

    def _update_tooltip(self):
        try:
            self.tray.setToolTip(
                "MarginTab · 已停靠 %d · 已置顶 %d" % (len(self.docked_items), len(self.pinned_items))
            )
        except Exception:
            pass

    def _on_hotkeys(self, status):
        self.hotkeysPage.set_status(status)

    def _on_enabled(self, on):
        self.cfg = self.native.get_config()
        if hasattr(self, "act_enable"):
            self.act_enable.blockSignals(True)
            self.act_enable.setChecked(bool(on))
            self.act_enable.blockSignals(False)

    def _on_config_changed(self):
        self.cfg = self.native.get_config()
        self.refresh_pages()

    def _on_toast(self, title, content):
        if self.isVisible() and self.isActiveWindow():
            InfoBar.info(
                title=title, content=content, duration=2200,
                position=InfoBarPosition.TOP_RIGHT, parent=self,
            )
        elif self.tray is not None:
            self.tray.showMessage(title, content, QSystemTrayIcon.Information, 2500)

    # ------------------------------------------------------------ config edits
    def _apply(self, cfg):
        self.cfg = cfg
        self.native.apply_config(cfg)
        C.save(cfg)

    def refresh_pages(self):
        for p in self.pages:
            try:
                p.reload()
            except Exception:
                pass
        try:
            self.themeBtn.set_theme_key(self.cfg.get("theme", "auto"))
        except Exception:
            pass

    def update_dock(self, key, value):
        cfg = self.native.get_config()
        cfg["dock"][key] = value
        self._apply(cfg)

    def update_dock_multi(self, values):
        cfg = self.native.get_config()
        for k, v in values.items():
            cfg["dock"][k] = v
        self._apply(cfg)

    def update_edge(self, edge, on):
        cfg = self.native.get_config()
        cfg["dock"]["edges"][edge] = bool(on)
        self._apply(cfg)

    def update_theme(self, theme):
        theme = theme if theme in _THEMES else "auto"
        setTheme(_THEMES[theme])
        setThemeColor(_ACCENT)
        cfg = self.native.get_config()
        cfg["theme"] = theme
        self._apply(cfg)
        try:
            self.themeBtn.set_theme_key(theme)
        except Exception:
            pass

    def update_hotkey(self, action, text):
        cfg = self.native.get_config()
        cfg["hotkeys"][action] = text
        self._apply(cfg)

    def reset_hotkeys(self):
        cfg = self.native.get_config()
        cfg["hotkeys"] = dict(C.DEFAULT_HOTKEYS)
        self._apply(cfg)
        self.hotkeysPage.reload()

    def set_enabled(self, on):
        cfg = self.native.get_config()
        cfg["enabled"] = bool(on)
        self._apply(cfg)

    def add_auto_pin(self, process, name):
        cfg = self.native.get_config()
        items = cfg.setdefault("auto_pin", [])
        if any((e.get("process") or "").lower() == process.lower() for e in items):
            return False
        items.append({"process": process, "title": name})
        self._apply(cfg)
        self.refresh_pages()
        return True

    def remove_auto_pin(self, process):
        cfg = self.native.get_config()
        items = cfg.get("auto_pin", [])
        before = len(items)
        items[:] = [e for e in items if (e.get("process") or "").lower() != process.lower()]
        if len(items) != before:
            self._apply(cfg)
            self.refresh_pages()
            return True
        return False

    def add_auto_dock(self, process, name, exe="", edge="left"):
        cfg = self.native.get_config()
        items = cfg.setdefault("auto_dock", [])
        if any((e.get("process") or "").lower() == process.lower() for e in items):
            return False
        item = {"process": process, "title": name, "edge": edge if edge in ("left", "right", "top", "bottom") else "left"}
        if exe:
            item["exe"] = exe
        items.append(item)
        self._apply(cfg)
        self.refresh_pages()
        return True

    def remove_auto_dock(self, process):
        cfg = self.native.get_config()
        items = cfg.get("auto_dock", [])
        before = len(items)
        items[:] = [e for e in items if (e.get("process") or "").lower() != process.lower()]
        proc = (process or "").strip().lower()
        # removing an app also resets its per-app style (incl. taskbar hiding)
        # and per-app colour, so the app gets its taskbar button back
        styles = cfg["dock"].get("app_styles") or {}
        had_style = proc in styles
        if had_style:
            del styles[proc]
        colors = cfg["dock"].get("app_colors") or {}
        had_color = proc in colors
        if had_color:
            del colors[proc]
        if len(items) != before or had_style or had_color:
            self._apply(cfg)
            self.refresh_pages()
            return True
        return False

    def set_app_color(self, process, value):
        """Set per-app strip colour: "#RRGGBB" or "auto" (from app icon)."""
        proc = (process or "").strip().lower()
        if not proc:
            return False
        val = "auto" if str(value).strip().lower() == "auto" else QColor(value).name().upper()
        cfg = self.native.get_config()
        colors = cfg["dock"].setdefault("app_colors", {})
        if colors.get(proc) == val:
            return False
        colors[proc] = val
        self._apply(cfg)
        self.refresh_pages()
        return True

    def add_app_color(self, process, exe="", value="auto"):
        proc = (process or "").strip().lower()
        if not proc:
            return False
        cfg = self.native.get_config()
        colors = cfg["dock"].setdefault("app_colors", {})
        if proc in colors:
            return False
        colors[proc] = "auto" if str(value).strip().lower() == "auto" else QColor(value).name().upper()
        self._apply(cfg)
        self.refresh_pages()
        return True

    def remove_app_color(self, process):
        proc = (process or "").strip().lower()
        cfg = self.native.get_config()
        colors = cfg["dock"].get("app_colors", {})
        if proc in colors:
            del colors[proc]
            self._apply(cfg)
            self.refresh_pages()
            return True
        return False

    def dock_process_now(self, process, edge="left"):
        """Immediately dock all running windows of `process` (after the user
        picked it in the dock page)."""
        try:
            self.native.dock_process(process, edge)
            return True
        except Exception:
            return False

    def move_docked_process(self, process, edge="left"):
        """Immediately move every already-docked window of `process` to `edge`
        (used when the edge is switched in the desktop overlay)."""
        try:
            self.native.move_process(process, edge)
            return True
        except Exception:
            return False

    def set_auto_dock_edge(self, process, edge):
        edge = edge if edge in ("left", "right", "top", "bottom") else "left"
        cfg = self.native.get_config()
        changed = False
        for e in cfg.setdefault("auto_dock", []):
            if (e.get("process") or "").lower() == process.lower() and e.get("edge") != edge:
                e["edge"] = edge
                changed = True
        if changed:
            self._apply(cfg)
            self.refresh_pages()
        return changed

    # ------------------------------------------------------------ per-app styles
    def _refresh_dock_apps(self):
        try:
            self.dockPage.refresh_apps()
        except Exception:
            self.refresh_pages()

    def set_app_style(self, process, patch):
        """Update per-app strip style keys in dock.app_styles[proc]:
        strip_opacity / visible_pixels / strip_length_mode / hide_taskbar."""
        proc = (process or "").strip().lower()
        if not proc or not isinstance(patch, dict):
            return False
        cfg = self.native.get_config()
        styles = cfg["dock"].setdefault("app_styles", {})
        st = styles.setdefault(proc, {})
        changed = False
        for k, v in patch.items():
            if k == "strip_opacity":
                try:
                    v = max(10, min(100, int(v)))
                except Exception:
                    continue
            elif k == "visible_pixels":
                try:
                    v = max(4, min(40, int(v)))
                except Exception:
                    continue
            elif k == "strip_length_mode":
                if v not in ("custom", "full", "window", "none"):
                    continue
            elif k == "hide_taskbar":
                v = bool(v)
            else:
                continue
            if st.get(k) != v:
                st[k] = v
                changed = True
        if changed:
            self._apply(cfg)
            self._refresh_dock_apps()
        return changed

    def set_app_edge_pos(self, process, edge, align=None, offset=None, length=None, extra=None):
        """Update one edge's strip position / length for a single application
        (dock.app_styles[proc].edge_pos[edge])."""
        proc = (process or "").strip().lower()
        if not proc or edge not in ("left", "right", "top", "bottom"):
            return False
        cfg = self.native.get_config()
        d = cfg["dock"]
        styles = d.setdefault("app_styles", {})
        st = styles.setdefault(proc, {})
        gep = d.get("edge_pos") if isinstance(d.get("edge_pos"), dict) else {}

        def base_edge(e):
            g = gep.get(e) if isinstance(gep.get(e), dict) else {}
            al = g.get("align", d.get("strip_align", "window"))
            if al not in ("window", "start", "center", "end", "custom"):
                al = "window"
            try:
                off = max(0, min(8000, int(g.get("offset", d.get("strip_offset", 0)))))
            except Exception:
                off = 0
            try:
                ln = max(40, min(3000, int(g.get("length", d.get("strip_length", 200)))))
            except Exception:
                ln = 200
            return {"align": al, "offset": off, "length": ln}

        ep_app = st.get("edge_pos")
        ep_app = {k: dict(v) for k, v in ep_app.items() if isinstance(v, dict)} if isinstance(ep_app, dict) else {}
        for e in ("left", "right", "top", "bottom"):
            b = base_edge(e)
            cur = ep_app.get(e)
            if not isinstance(cur, dict):
                ep_app[e] = b
            else:
                if cur.get("align") not in ("window", "start", "center", "end", "custom"):
                    cur["align"] = b["align"]
                try:
                    cur["offset"] = max(0, min(8000, int(cur.get("offset", b["offset"]))))
                except Exception:
                    cur["offset"] = b["offset"]
                try:
                    cur["length"] = max(40, min(3000, int(cur.get("length", b["length"]))))
                except Exception:
                    cur["length"] = b["length"]
        cur = ep_app[edge]
        if align is not None:
            cur["align"] = align if align in ("window", "start", "center", "end", "custom") else "window"
        if offset is not None:
            try:
                cur["offset"] = max(0, min(8000, int(offset)))
            except Exception:
                pass
        if length is not None:
            try:
                cur["length"] = max(40, min(3000, int(length)))
            except Exception:
                pass
        ep_app[edge] = cur
        st["edge_pos"] = ep_app
        if isinstance(extra, dict):
            lm = extra.get("strip_length_mode")
            if lm in ("custom", "full", "window", "none"):
                st["strip_length_mode"] = lm
        self._apply(cfg)
        self._refresh_dock_apps()
        return True

    def toast(self, title, content):
        self._on_toast(title, content)

    def show_magnet_preview(self, px, guard=0):
        try:
            self.magnetPreview.show_for(px, guard)
        except Exception:
            pass

    def _on_drag_magnet(self, px, guard):
        """While the user drags a window near a dock edge, keep the magnet
        distance preview visible until the drag ends or leaves the zone."""
        try:
            if px <= 0:
                self.magnetPreview.hide_preview()
            else:
                self.magnetPreview.show_persistent(px, guard)
        except Exception:
            pass

    # ------------------------------------------------------------ onboarding
    def show_onboarding(self):
        try:
            dlg = OnboardingDialog(self)
            dlg.exec()
            cfg = self.native.get_config()
            cfg["show_onboarding"] = not dlg.dont_remind()
            self._apply(cfg)
        except Exception:
            try:
                import traceback
                with open(C.log_path(), "a", encoding="utf-8") as f:
                    f.write("[onboarding] error: %s\n" % traceback.format_exc())
            except Exception:
                pass

    def set_show_onboarding(self, on):
        cfg = self.native.get_config()
        cfg["show_onboarding"] = bool(on)
        self._apply(cfg)

    def set_check_updates(self, on):
        cfg = self.native.get_config()
        cfg["check_updates"] = bool(on)
        self._apply(cfg)

    # ------------------------------------------------------------ updates
    def check_updates(self, manual=False):
        if self._update_busy:
            if manual:
                self.toast("检查更新", "正在检查更新，请稍候…")
            return
        cfg = self.native.get_config()
        if not manual and not cfg.get("check_updates", True):
            return
        self._update_busy = True
        if manual and hasattr(self, "settingsPage"):
            self.settingsPage.set_update_status("正在检查更新…")
        repo = cfg.get("update_repo", updater.DEFAULT_REPO)
        cur = APP_VERSION

        def work():
            try:
                info = updater.fetch_latest(repo, version=cur)
                status = "new" if (info and updater.is_newer(info.get("version"), cur)) else "latest"
            except Exception:
                info = None
                status = "error"
            self.updateResult.emit({"status": status, "info": info, "manual": bool(manual)})

        threading.Thread(target=work, daemon=True).start()

    def _on_update_result(self, res):
        self._update_busy = False
        status = res.get("status")
        info = res.get("info") or {}
        manual = bool(res.get("manual"))
        sp = getattr(self, "settingsPage", None)
        if status == "new":
            self._latest_update = info
            if sp is not None:
                sp.set_update_status("发现新版本 %s" % info.get("version", ""))
            if self.isVisible() or manual:
                self._prompt_update(info)
            else:
                try:
                    self.tray.showMessage(
                        "MarginTab 有新版本",
                        "发现新版本 %s，右键托盘「检查更新」或打开设置即可安装" % info.get("version", ""),
                        QSystemTrayIcon.Information, 4000,
                    )
                except Exception:
                    pass
        elif status == "latest":
            if sp is not None:
                sp.set_update_status("已是最新版本")
            if manual:
                self.toast("检查更新", "当前已是最新版本（%s）" % APP_VERSION)
        else:
            if sp is not None:
                sp.set_update_status("检查更新失败")
            if manual:
                self.toast("检查更新", "检查更新失败，请检查网络连接后重试")

    def _prompt_update(self, info):
        try:
            dlg = UpdateDialog(info, APP_VERSION, self)
            ok = bool(dlg.exec())
        except Exception:
            ok = False
        if not ok:
            return
        if not info.get("zip_url"):
            webbrowser.open(str(info.get("page_url") or ""))
            return
        self._start_update(info)

    def _start_update(self, info):
        dlg = None
        try:
            dlg = QProgressDialog("正在下载新版本 %s…" % info.get("version", ""), "", 0, 100, self)
            dlg.setWindowTitle("MarginTab 更新")
            dlg.setCancelButton(None)
            dlg.setWindowModality(Qt.WindowModal)
            dlg.setMinimumDuration(0)
            dlg.setValue(0)
            dlg.show()
            QApplication.processEvents()

            def prog(done, total):
                if total > 0:
                    dlg.setValue(min(100, int(done * 100 / total)))
                QApplication.processEvents()

            # remember every docked window (position / size / edge / colour)
            # and put them back to their normal positions before quitting, so
            # the new version can restore the exact docking after it starts
            state_file = None
            try:
                snap = self.native.snapshot_docked()
                path = C.docked_state_path()
                if snap:
                    with open(path, "w", encoding="utf-8") as f:
                        json.dump({"version": APP_VERSION, "windows": snap}, f, ensure_ascii=False, indent=2)
                    state_file = path
                elif os.path.isfile(path):
                    try:
                        os.remove(path)
                    except Exception:
                        pass
            except Exception:
                state_file = None
            try:
                self.native.undock_all()
                QApplication.processEvents()
                time.sleep(0.25)
            except Exception:
                pass

            updater.download_and_apply(
                info, C.app_dir(), sys.executable, progress=prog,
                extra_files=[state_file] if state_file else None,
            )
            try:
                dlg.close()
            except Exception:
                pass
            self.quit_app()
        except Exception:
            try:
                if dlg is not None:
                    dlg.close()
            except Exception:
                pass
            self.toast("更新失败", "下载或安装失败，已为你打开 GitHub 下载页")
            try:
                webbrowser.open(str(info.get("page_url") or ""))
            except Exception:
                pass

    # ------------------------------------------------------------ window events
    def resizeEvent(self, e):
        super().resizeEvent(e)
        tb = getattr(self, "titleBar", None)
        if tb is not None:
            tb.move(_TITLE_LEFT, 0)
            tb.resize(max(0, self.width() - _TITLE_LEFT), tb.height())

    def show_and_raise(self):
        if self.isMinimized():
            self.showNormal()
        else:
            self.show()
        self.setWindowState((self.windowState() & ~Qt.WindowMinimized) | Qt.WindowActive)
        self.activateWindow()
        self.raise_()

    def closeEvent(self, e):
        if self._quitting:
            super().closeEvent(e)
            return
        e.ignore()
        self.hide()
        if not self._tray_tip_shown:
            self._tray_tip_shown = True
            self.tray.showMessage(
                "MarginTab",
                "已最小化到托盘，快捷键仍在后台生效；右键托盘图标可退出。",
                QSystemTrayIcon.Information,
                3000,
            )

    def quit_app(self):
        self._quitting = True
        try:
            self.native.quit()
        except Exception:
            pass
        try:
            self.tray.hide()
        except Exception:
            pass
        QApplication.quit()
