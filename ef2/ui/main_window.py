"""Main Fluent window, tray icon and bridge wiring for MarginTab."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QSystemTrayIcon, QMenu, QWidget, QSizePolicy
from qfluentwidgets import (
    FluentWindow, NavigationItemPosition, NavigationToolButton, FluentIcon as FIF,
    InfoBar, InfoBarPosition, Theme, setTheme, setThemeColor, ToolTipFilter, isDarkTheme,
)

from .. import config as C
from .widgets import make_app_icon, HudToast, MagnetPreview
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
        self.dockPage.set_docked([])
        self.pinPage.set_pinned([])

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

    def _on_docked(self, items):
        self.docked_items = list(items)
        self.dockPage.set_docked(self.docked_items)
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
        if len(items) != before:
            self._apply(cfg)
            self.refresh_pages()
            return True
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

    def toast(self, title, content):
        self._on_toast(title, content)

    def show_magnet_preview(self, px, guard=0):
        try:
            self.magnetPreview.show_for(px, guard)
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
