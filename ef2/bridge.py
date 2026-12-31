"""Qt signal bridge between the native worker thread and the GUI thread."""

from PySide6.QtCore import QObject, Signal


class Bridge(QObject):
    dockedChanged = Signal(list)      # list of dicts: hwnd,title,process,edge,state
    pinnedChanged = Signal(list)      # list of dicts: hwnd,title,process,auto
    hotkeysChanged = Signal(dict)     # action -> True/False/None
    enabledChanged = Signal(bool)
    configChanged = Signal()          # native side changed config (exclude hotkey)
    toast = Signal(str, str)          # title, content
    hud = Signal(str)                 # one-line status hint shown at screen center
    dragMagnet = Signal(int, int)     # while dragging: (magnet px, guard px); px=0 hides the preview
