"""Enumerate running applications (visible top-level windows, grouped by process)."""

import os

from . import winapi as W

SKIP_CLASSES = {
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
}


def running_apps():
    seen = {}
    for h in W.enum_windows():
        try:
            if not W.user32.IsWindowVisible(h):
                continue
            if W.get_pid(h) == os.getpid():
                continue
            cls = W.get_class(h)
            if cls in SKIP_CLASSES:
                continue
            title = W.get_title(h)
            if not title:
                continue
            proc, exe = W.get_process(h)
            if not proc:
                continue
            key = proc.lower()
            if key in seen:
                continue
            seen[key] = {
                "process": proc,
                "exe": exe,
                "name": os.path.splitext(proc)[0],
                "title": title,
                "class": cls,
                "hwnd": h,
            }
        except Exception:
            continue
    return sorted(seen.values(), key=lambda a: a["name"].lower())
