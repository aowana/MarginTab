"""MarginTab entry point.

Usage:
    python margintab.py
"""

import ctypes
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

    win = MainWindow(native, bridge)
    # launched by Windows startup → stay silently in the tray, no main window
    silent = any(a in sys.argv[1:] for a in ("--autostart", "--minimized", "--silent", "--tray"))
    if not silent:
        win.show()

    rc = app.exec()
    try:
        native.quit()
        native.join(timeout=1.5)
    except Exception:
        pass
    return rc


if __name__ == "__main__":
    sys.exit(main())
