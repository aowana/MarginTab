"""MarginTab entry point.

Usage:
    python margintab.py
"""

import ctypes
import json
import os
import sys

# make sure the project directory is importable when launched from anywhere
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402
from qfluentwidgets import setTheme, Theme  # noqa: E402

from ef2 import config as C  # noqa: E402
from ef2.bridge import Bridge  # noqa: E402
from ef2.native import NativeThread  # noqa: E402
from ef2.ui.main_window import MainWindow  # noqa: E402
from ef2.ui.widgets import make_app_icon  # noqa: E402
from ef2.ui.pages import set_autostart  # noqa: E402


def _single_instance_mutex():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    handle = kernel32.CreateMutexW(None, False, "MarginTab_SingleInstance")
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        return None
    return handle


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    mutex = _single_instance_mutex()
    if mutex is None:
        QMessageBox.information(None, "MarginTab", "MarginTab 已经在运行了。\n请查看系统托盘图标。")
        return 0

    cfg = C.load()
    themes = {"auto": Theme.AUTO, "light": Theme.LIGHT, "dark": Theme.DARK}
    setTheme(themes.get(cfg.get("theme", "auto"), Theme.AUTO))
    icon = make_app_icon()
    app.setWindowIcon(icon)

    # keep the autostart registry command in sync (must include --autostart)
    if cfg.get("autostart") and getattr(sys, "frozen", False):
        try:
            set_autostart(True)
        except Exception:
            pass

    bridge = Bridge()
    native = NativeThread(cfg, bridge)
    native.start()

    # restore windows docked before an in-app update (written by the old
    # version into docked_state.json and copied next to the new exe)
    try:
        state_path = C.docked_state_path()
        if os.path.isfile(state_path):
            data = None
            try:
                with open(state_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except Exception:
                data = None
            wins = data.get("windows") if isinstance(data, dict) else data
            if isinstance(wins, list) and wins:
                native.restore_docked(wins)
                with open(C.log_path(), "a", encoding="utf-8") as f:
                    f.write("[restore] queued %d docked windows from previous version\n" % len(wins))
            try:
                os.remove(state_path)
            except Exception:
                pass
    except Exception:
        pass

    win = MainWindow(native, bridge)
    # launched by Windows startup → stay silently in the tray, no main window
    silent = any(a in sys.argv[1:] for a in ("--autostart", "--minimized", "--silent", "--tray"))
    if not silent:
        win.show()
        # first run (or "启动时显示新手引导" enabled): show the welcome guide
        if cfg.get("show_onboarding", True):
            from PySide6.QtCore import QTimer

            def _show_guide():
                try:
                    with open(C.log_path(), "a", encoding="utf-8") as f:
                        f.write("[onboarding] open welcome guide\n")
                except Exception:
                    pass
                win.show_onboarding()

            QTimer.singleShot(800, _show_guide)

    rc = app.exec()
    try:
        native.quit()
        native.join(timeout=1.5)
    except Exception:
        pass
    return rc


if __name__ == "__main__":
    sys.exit(main())
