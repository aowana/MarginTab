"""Shared Fluent widgets and helpers for MarginTab."""

import os
import time

from PySide6.QtCore import Qt, QSize, Signal, QFileInfo, QTimer, QRect, QRectF, QPointF
from PySide6.QtGui import (
    QIcon, QPixmap, QPainter, QColor, QBrush, QLinearGradient, QRadialGradient,
    QPainterPath, QPen, QCursor, QGuiApplication, QFont,
)
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QSizePolicy, QFileIconProvider,
    QListWidgetItem,
)
from qfluentwidgets import (
    SimpleCardWidget, SubtitleLabel, BodyLabel, CaptionLabel, PushButton,
    ToolButton, ListWidget, MessageBoxBase, Theme, FluentIcon as FIF, isDarkTheme,
    LineEdit,
)

from .. import winapi as W
from ..easing import REVEAL_CURVES, reveal_ease, custom_ease, CUSTOM_DEFAULT_P1, CUSTOM_DEFAULT_P2

_icon_provider = QFileIconProvider()
_icon_cache = {}


def _render_icon_pixmap(size):
    """Draw the MarginTab icon (#29F1FF cyan color scheme) at a given pixel size."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setRenderHint(QPainter.SmoothPixmapTransform, True)
    p.scale(size / 256.0, size / 256.0)

    # squircle background: deep cyan -> #29F1FF -> light cyan
    bg = QPainterPath()
    bg.addRoundedRect(8, 8, 240, 240, 58, 58)
    grad = QLinearGradient(0, 0, 256, 256)
    grad.setColorAt(0.0, QColor("#0AA6C9"))
    grad.setColorAt(0.5, QColor("#29F1FF"))
    grad.setColorAt(1.0, QColor("#7DF7FF"))
    p.fillPath(bg, QBrush(grad))

    # soft highlight behind the tab
    glow = QRadialGradient(56, 128, 96)
    glow.setColorAt(0.0, QColor(255, 255, 255, 105))
    glow.setColorAt(1.0, QColor(255, 255, 255, 0))
    p.fillPath(bg, QBrush(glow))

    # window shadow + cool white body
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(8, 60, 82, 80))
    p.drawRoundedRect(94, 62, 132, 140, 20, 20)
    p.setBrush(QColor(247, 254, 255, 252))
    p.drawRoundedRect(88, 54, 132, 140, 20, 20)

    # window content lines (deep teal title + cyan rows)
    p.setBrush(QColor(14, 116, 144, 245))
    p.drawRoundedRect(106, 74, 96, 13, 6, 6)
    p.setBrush(QColor(103, 232, 249, 255))
    p.drawRoundedRect(106, 103, 94, 10, 5, 5)
    p.drawRoundedRect(106, 124, 70, 10, 5, 5)
    p.drawRoundedRect(106, 145, 84, 10, 5, 5)

    # dark teal "side tab" on the screen edge
    tab = QPainterPath()
    tab.addRoundedRect(30, 80, 40, 96, 20, 20)
    tgrad = QLinearGradient(30, 80, 70, 176)
    tgrad.setColorAt(0.0, QColor("#0E7490"))
    tgrad.setColorAt(1.0, QColor("#155E75"))
    p.fillPath(tab, QBrush(tgrad))
    p.setBrush(QColor(255, 255, 255, 120))
    p.drawRoundedRect(42, 96, 8, 44, 4, 4)

    # cursor arrow pointing at the tab
    p.save()
    p.translate(60, 148)
    p.scale(2.25, 2.25)
    arrow = QPainterPath()
    arrow.moveTo(0, 0)
    arrow.lineTo(0, 15)
    arrow.lineTo(4.2, 11.2)
    arrow.lineTo(7.2, 17.6)
    arrow.lineTo(10.0, 16.2)
    arrow.lineTo(7.0, 10.0)
    arrow.lineTo(12.2, 10.0)
    arrow.closeSubpath()
    p.setPen(QPen(QColor(8, 51, 68), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(QColor(255, 255, 255))
    p.drawPath(arrow)
    p.restore()

    p.end()
    return pm


def make_app_icon():
    """Build the application icon (multi-size, no external asset needed)."""
    icon = QIcon()
    for s in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(_render_icon_pixmap(s))
    return icon


def mute_label(label):
    """Make secondary / description text visibly lighter than titles in both themes."""
    try:
        # FluentLabelBase.setTextColor(light, dark) takes two QColors
        label.setTextColor(QColor(0, 0, 0, 128), QColor(255, 255, 255, 148))
    except Exception:
        pass
    return label


def icon_for_exe(exe_path):
    if not exe_path:
        return QIcon()
    key = exe_path.lower()
    if key in _icon_cache:
        return _icon_cache[key]
    icon = QIcon()
    try:
        if os.path.isfile(exe_path):
            icon = _icon_provider.icon(QFileInfo(exe_path))
    except Exception:
        icon = QIcon()
    _icon_cache[key] = icon
    return icon


def pretty_hotkey(text):
    if not text:
        return ""
    rep = {
        "Left": "←", "Right": "→", "Up": "↑", "Down": "↓",
        "PageUp": "PgUp", "PageDown": "PgDn", "Space": "空格",
        "Enter": "回车", "Backspace": "退格", "Delete": "Del", "Insert": "Ins",
    }
    return "+".join(rep.get(p, p) for p in text.split("+"))


def qt_key_to_name(key):
    """Map a Qt key code to the canonical key name used by ef2.hotkeys."""
    if Qt.Key_A <= key <= Qt.Key_Z:
        return chr(key)
    if Qt.Key_0 <= key <= Qt.Key_9:
        return chr(key)
    if Qt.Key_F1 <= key <= Qt.Key_F12:
        return "F%d" % (key - Qt.Key_F1 + 1)
    table = {
        Qt.Key_Left: "Left", Qt.Key_Right: "Right", Qt.Key_Up: "Up", Qt.Key_Down: "Down",
        Qt.Key_Home: "Home", Qt.Key_End: "End", Qt.Key_PageUp: "PageUp", Qt.Key_PageDown: "PageDown",
        Qt.Key_Insert: "Insert", Qt.Key_Delete: "Delete", Qt.Key_Space: "Space", Qt.Key_Tab: "Tab",
        Qt.Key_Return: "Enter", Qt.Key_Enter: "Enter", Qt.Key_Backspace: "Backspace",
        Qt.Key_Pause: "Pause", Qt.Key_Print: "PrintScreen",
        Qt.Key_Minus: "-", Qt.Key_Equal: "=", Qt.Key_BracketLeft: "[", Qt.Key_BracketRight: "]",
        Qt.Key_Backslash: "\\", Qt.Key_Semicolon: ";", Qt.Key_Apostrophe: "'",
        Qt.Key_Comma: ",", Qt.Key_Period: ".", Qt.Key_Slash: "/", Qt.Key_QuoteLeft: "`",
    }
    return table.get(key)


class Card(SimpleCardWidget):
    """A rounded card with optional title / description and a vertical layout."""

    def __init__(self, title=None, desc=None, parent=None):
        super().__init__(parent)
        self.vbox = QVBoxLayout(self)
        self.vbox.setContentsMargins(20, 16, 20, 16)
        self.vbox.setSpacing(8)
        if title:
            self.vbox.addWidget(SubtitleLabel(title))
        if desc:
            d = mute_label(CaptionLabel(desc))
            d.setWordWrap(True)
            self.vbox.addWidget(d)

    def add(self, widget):
        self.vbox.addWidget(widget)
        return widget

    def add_layout(self, layout):
        self.vbox.addLayout(layout)
        return layout


class Row(QWidget):
    """Title + description on the left, control(s) on the right."""

    def __init__(self, title, desc=None, control=None, parent=None):
        super().__init__(parent)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 4, 0, 4)
        h.setSpacing(16)

        v = QVBoxLayout()
        v.setSpacing(2)
        v.addWidget(BodyLabel(title))
        if desc:
            d = mute_label(CaptionLabel(desc))
            d.setWordWrap(True)
            v.addWidget(d)
        h.addLayout(v, 1)

        if control is not None:
            controls = control if isinstance(control, (list, tuple)) else [control]
            for c in controls:
                if isinstance(c, QWidget):
                    h.addWidget(c, 0, Qt.AlignRight | Qt.AlignVCenter)

        self.control_layout = h


class HotkeyEdit(PushButton):
    """Button that records a key combination when clicked."""

    hotkeyChanged = Signal(str)

    def __init__(self, text="", parent=None):
        super().__init__(parent)
        self.setFixedWidth(210)
        self._text = text or ""
        self._recording = False
        self._refresh()
        self.clicked.connect(self._begin)
        self.setFocusPolicy(Qt.StrongFocus)

    def text_value(self):
        return self._text

    def set_hotkey(self, text):
        self._text = text or ""
        self._recording = False
        self._refresh()

    def _refresh(self):
        self.setText(pretty_hotkey(self._text) if self._text else "未设置（点击设置）")

    def _begin(self):
        self._recording = True
        self.setText("请按下快捷键…")
        self.setFocus()

    def keyPressEvent(self, e):
        if not self._recording:
            super().keyPressEvent(e)
            return
        key = e.key()
        mods = e.modifiers()
        if key in (Qt.Key_Control, Qt.Key_Shift, Qt.Key_Alt, Qt.Key_Meta, Qt.Key_AltGr):
            return
        if key == Qt.Key_Escape:
            self._recording = False
            self._refresh()
            return
        if key in (Qt.Key_Backspace, Qt.Key_Delete) and mods == Qt.NoModifier:
            self._text = ""
            self._recording = False
            self._refresh()
            self.hotkeyChanged.emit("")
            return
        name = qt_key_to_name(key)
        if not name:
            return
        parts = []
        if mods & Qt.ControlModifier:
            parts.append("Ctrl")
        if mods & Qt.AltModifier:
            parts.append("Alt")
        if mods & Qt.ShiftModifier:
            parts.append("Shift")
        if mods & Qt.MetaModifier:
            parts.append("Win")
        parts.append(name)
        self._text = "+".join(parts)
        self._recording = False
        self._refresh()
        self.hotkeyChanged.emit(self._text)

    def focusOutEvent(self, e):
        if self._recording:
            self._recording = False
            self._refresh()
        super().focusOutEvent(e)


class AppRow(QWidget):
    """A list row: 32px icon, title, subtitle, and trailing action buttons."""

    def __init__(self, icon, title, subtitle="", buttons=None, parent=None):
        super().__init__(parent)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 2, 0, 2)
        h.setSpacing(12)

        ic = QLabel(self)
        ic.setFixedSize(32, 32)
        ic.setAlignment(Qt.AlignCenter)
        if icon is None or icon.isNull():
            icon = FIF.APPLICATION.icon()
        ic.setPixmap(icon.pixmap(32, 32))
        h.addWidget(ic)

        v = QVBoxLayout()
        v.setSpacing(1)
        t = BodyLabel(title, self)
        t.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        v.addWidget(t)
        if subtitle:
            s = mute_label(CaptionLabel(subtitle, self))
            v.addWidget(s)
        h.addLayout(v, 1)

        for b in buttons or []:
            if isinstance(b, QWidget):
                h.addWidget(b, 0, Qt.AlignVCenter)


def clear_layout(layout):
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.setParent(None)
            w.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


class AppPickerDialog(MessageBoxBase):
    """Modal dialog listing running applications to pick one."""

    def __init__(self, apps, parent=None, title="选择应用"):
        super().__init__(parent)
        self._apps = apps
        self.titleLabel = SubtitleLabel(title, self)
        self.viewLayout.addWidget(self.titleLabel)

        self.list = ListWidget(self)
        self.list.setMinimumHeight(320)
        for a in apps:
            item = QListWidgetItem(icon_for_exe(a.get("exe")), "%s    %s" % (a["name"], a["process"]))
            item.setData(Qt.UserRole, a)
            item.setSizeHint(QSize(0, 42))
            self.list.addItem(item)
        self.viewLayout.addWidget(self.list)

        self.yesButton.setText("添加")
        self.cancelButton.setText("取消")
        self.widget.setMinimumWidth(480)
        self.list.itemDoubleClicked.connect(lambda *_: self.yesButton.click())

    def validate(self):
        return self.list.currentRow() >= 0

    def selected(self):
        it = self.list.currentItem()
        return it.data(Qt.UserRole) if it is not None else None


class StatusPill(QLabel):
    """Small rounded status label."""

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumHeight(24)
        self.setStyleSheet(
            "QLabel { border-radius: 12px; padding: 2px 10px; background: rgba(128,128,128,0.16); }"
        )


class HudToast(QWidget):
    """One-line status hint shown at the center of the screen (click-through, topmost)."""

    def __init__(self):
        flags = (
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
            | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput
        )
        super().__init__(None, flags)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.label = QLabel("", self)
        self.label.setAlignment(Qt.AlignCenter)
        self.label.setStyleSheet(
            "QLabel { background-color: rgba(24, 24, 28, 224); color: #FFFFFF;"
            " border-radius: 14px; padding: 12px 28px; font-size: 18px; font-weight: 600;"
            " font-family: 'Microsoft YaHei UI', 'Segoe UI', sans-serif; }"
        )
        lay.addWidget(self.label)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def show_message(self, text):
        if not text:
            return
        self.label.setText(text)
        self.label.adjustSize()
        self.adjustSize()
        scr = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        if scr is not None:
            g = scr.availableGeometry()
            self.move(g.center().x() - self.width() // 2, g.center().y() - self.height() // 2 - 40)
        self.show()
        self.raise_()
        self._timer.start(1400)


class MagnetPreview(QWidget):
    """Full-screen click-through overlay showing the magnet distance on the real screen."""

    def __init__(self):
        flags = (
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
            | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput
        )
        super().__init__(None, flags)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._px = 40
        self._guard = 0
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def show_for(self, px, guard=0, duration=2600):
        try:
            self._px = max(1, int(px))
        except Exception:
            self._px = 40
        try:
            self._guard = max(0, int(guard))
        except Exception:
            self._guard = 0
        scr = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        if scr is not None:
            self.setGeometry(scr.geometry())
        self._timer.start(int(duration))
        self.show()
        self.raise_()
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        px = self._px
        guard = max(0, min(self._guard, w // 4, h // 4))
        band = max(1, min(px, w // 2 - guard, h // 2 - guard))

        # outermost guard band: reserved for Windows Aero Snap (cursor must touch
        # the very screen edge to trigger it)
        if guard > 0:
            p.setPen(QPen(QColor(210, 210, 215, 200), 1.2))
            p.setBrush(QColor(180, 180, 190, 70))
            p.drawRect(0, 0, w, guard)
            p.drawRect(0, h - guard, w, guard)
            p.drawRect(0, 0, guard, h)
            p.drawRect(w - guard, 0, guard, h)

        # inner magnet bands, shifted inward by `guard`; each exactly `px` wide
        p.setPen(QPen(QColor(41, 241, 255, 235), 1.5))
        p.setBrush(QColor(41, 241, 255, 58))
        p.drawRect(0, guard, w, band)
        p.drawRect(0, h - guard - band, w, band)
        p.drawRect(guard, 0, band, h)
        p.drawRect(w - guard - band, 0, band, h)

        # dimension marker on the left edge (over the magnet band)
        cy = h // 2
        p.setPen(QPen(QColor(255, 255, 255, 225), 1.5))
        p.drawLine(guard, cy, guard + band, cy)
        p.drawLine(guard, cy - 6, guard, cy + 6)
        p.drawLine(guard + band, cy - 6, guard + band, cy + 6)

        f_small = QFont("Microsoft YaHei UI", 10)
        f_small.setBold(True)
        p.setFont(f_small)
        fm = p.fontMetrics()
        th = fm.height() + 8
        lx = min(guard + band + 12, w - 160)
        # cyan label: magnet distance
        txt = "%d px" % px
        tw = fm.horizontalAdvance(txt) + 20
        ly = cy - th // 2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(24, 24, 28, 220))
        p.drawRoundedRect(lx, ly, tw, th, 7, 7)
        p.setPen(QColor(41, 241, 255))
        p.drawText(QRect(lx, ly, tw, th), Qt.AlignCenter, txt)
        # gray label: system snap guard
        if guard > 0:
            gtxt = "最外 %d px：系统分屏" % guard
            gw = fm.horizontalAdvance(gtxt) + 20
            gy = ly - th - 6
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(24, 24, 28, 200))
            p.drawRoundedRect(lx, gy, gw, th, 7, 7)
            p.setPen(QColor(215, 215, 220))
            p.drawText(QRect(lx, gy, gw, th), Qt.AlignCenter, gtxt)

        # center info card
        if guard > 0:
            title = "磁吸距离预览  ·  %d px（外留 %d px 给系统分屏）" % (px, guard)
            sub = "鼠标在最外侧 %d px 内松手 = Windows 自带分屏；鼠标在往里 %d px 的高亮区域内松手 = MarginTab 自动停靠" % (guard, px)
        else:
            title = "磁吸距离预览  ·  %d px" % px
            sub = "拖动窗口松手时，窗口边缘进入屏幕四边的高亮区域（宽 %d 像素）即会自动停靠" % px
        f_title = QFont("Microsoft YaHei UI", 13)
        f_title.setBold(True)
        f_sub = QFont("Microsoft YaHei UI", 9)
        p.setFont(f_title)
        fm1 = p.fontMetrics()
        w1 = fm1.horizontalAdvance(title)
        p.setFont(f_sub)
        fm2 = p.fontMetrics()
        w2 = fm2.horizontalAdvance(sub)
        cw = max(w1, w2) + 48
        ch = fm1.height() + fm2.height() + 36
        cx = (w - cw) // 2
        cyy = (h - ch) // 2
        p.setPen(QPen(QColor(41, 241, 255, 150), 1.2))
        p.setBrush(QColor(22, 22, 26, 235))
        p.drawRoundedRect(cx, cyy, cw, ch, 14, 14)
        p.setFont(f_title)
        p.setPen(QColor(255, 255, 255))
        p.drawText(QRect(cx, cyy + 10, cw, fm1.height()), Qt.AlignHCenter | Qt.AlignVCenter, title)
        p.setFont(f_sub)
        p.setPen(QColor(255, 255, 255, 175))
        p.drawText(QRect(cx, cyy + 14 + fm1.height(), cw, fm2.height()), Qt.AlignHCenter | Qt.AlignVCenter, sub)
        p.end()


class CurvePreview(QWidget):
    """AE-style graph of the selected reveal curve plus a looping mini demo of
    the docked window popping out along that curve."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._curve = "smooth"
        self._fn = reveal_ease("smooth")
        self._dur = 0.23
        self._pause = 0.65
        self._t0 = time.perf_counter()
        self.setMinimumHeight(174)
        self.setMaximumHeight(174)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    def set_curve(self, curve, duration_ms=None, custom_curves=None):
        self._curve = curve or "smooth"
        self._fn = reveal_ease(self._curve, custom_curves)
        if duration_ms is not None:
            try:
                self._dur = max(0.05, float(duration_ms) / 1000.0)
            except Exception:
                pass
        self._t0 = time.perf_counter()
        self.update()

    def set_duration(self, duration_ms):
        try:
            self._dur = max(0.05, float(duration_ms) / 1000.0)
        except Exception:
            pass
        self._t0 = time.perf_counter()
        self.update()

    def showEvent(self, e):
        self._t0 = time.perf_counter()
        self._timer.start()
        super().showEvent(e)

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)

    def _tick(self):
        self.update()

    def _phase(self):
        """Progress t in [0, 1] of the current demo cycle (holds 1 during pause)."""
        now = time.perf_counter()
        cyc = self._dur + self._pause
        el = now - self._t0
        if el >= cyc:
            self._t0 = now
            el = 0.0
        return min(1.0, el / self._dur)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        dark = bool(isDarkTheme())
        c_bg = QColor(255, 255, 255, 12) if dark else QColor(0, 0, 0, 8)
        c_border = QColor(255, 255, 255, 28) if dark else QColor(0, 0, 0, 26)
        c_grid = QColor(255, 255, 255, 24) if dark else QColor(0, 0, 0, 22)
        c_ref = QColor(255, 255, 255, 70) if dark else QColor(0, 0, 0, 70)
        c_text = QColor(255, 255, 255, 150) if dark else QColor(0, 0, 0, 140)
        c_cyan = QColor("#29F1FF") if dark else QColor("#0AA6C9")
        c_win = QColor(255, 255, 255, 42) if dark else QColor(255, 255, 255, 255)
        c_win_border = QColor(41, 241, 255, 200) if dark else QColor(10, 166, 201, 210)

        p.setPen(QPen(c_border, 1.0))
        p.setBrush(c_bg)
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), 10, 10)

        fn = self._fn
        t = self._phase()
        e = fn(t)

        # ---------------- graph (left)
        pad = 14
        side = h - pad * 2 - 4
        gx = pad + 6
        gy = (h - side) / 2.0
        samples = [fn(i / 96.0) for i in range(97)]
        ymin = min(0.0, min(samples))
        ymax = max(1.0, max(samples))
        m = 0.07 * (ymax - ymin)
        ymin -= m
        ymax += m
        span = ymax - ymin

        def mapx(tv):
            return gx + tv * side

        def mapy(v):
            return gy + side - (v - ymin) / span * side

        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 10) if dark else QColor(0, 0, 0, 6))
        p.drawRoundedRect(QRectF(gx, gy, side, side), 6, 6)
        # grid
        p.setPen(QPen(c_grid, 1.0, Qt.DashLine))
        for i in range(1, 4):
            xx = gx + side * i / 4.0
            p.drawLine(int(xx), int(gy), int(xx), int(gy + side))
            yy = gy + side * i / 4.0
            p.drawLine(int(gx), int(yy), int(gx + side), int(yy))
        # 0 / 1 value lines (AE value graph bounds)
        p.setPen(QPen(c_ref, 1.0, Qt.DashLine))
        p.drawLine(int(gx), int(mapy(0.0)), int(gx + side), int(mapy(0.0)))
        p.drawLine(int(gx), int(mapy(1.0)), int(gx + side), int(mapy(1.0)))
        # linear reference diagonal
        p.setPen(QPen(c_ref, 1.0, Qt.DotLine))
        p.drawLine(int(mapx(0.0)), int(mapy(0.0)), int(mapx(1.0)), int(mapy(1.0)))
        # curve
        path = QPainterPath()
        for i, v in enumerate(samples):
            px_, py_ = mapx(i / 96.0), mapy(v)
            if i == 0:
                path.moveTo(px_, py_)
            else:
                path.lineTo(px_, py_)
        p.setPen(QPen(c_cyan, 2.2))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        # moving point
        cx_, cy_ = mapx(t), mapy(e)
        p.setPen(QPen(QColor(c_cyan.red(), c_cyan.green(), c_cyan.blue(), 110), 1.2))
        p.drawLine(int(cx_), int(gy), int(cx_), int(gy + side))
        p.setPen(Qt.NoPen)
        p.setBrush(c_cyan)
        p.drawEllipse(QRectF(cx_ - 4.6, cy_ - 4.6, 9.2, 9.2))
        p.setBrush(QColor(255, 255, 255, 235))
        p.drawEllipse(QRectF(cx_ - 1.7, cy_ - 1.7, 3.4, 3.4))

        # ---------------- mini demo (right)
        dx = gx + side + 26
        dw = w - dx - pad - 4
        if dw > 90:
            dh = side
            dy = gy
            box = QPainterPath()
            box.addRoundedRect(QRectF(dx, dy, dw, dh), 8, 8)
            p.setPen(QPen(c_border, 1.0))
            p.setBrush(QColor(0, 0, 0, 30) if dark else QColor(0, 0, 0, 8))
            p.drawPath(box)
            win_w = min(max(120.0, dw * 0.40), 260.0)
            win_h = min(max(58.0, dh * 0.58), 96.0)
            rest_x = dx + dw * 0.32
            p.save()
            p.setClipPath(box)
            # rest-position guide
            p.setPen(QPen(c_ref, 1.0, Qt.DashLine))
            p.drawLine(int(rest_x), int(dy), int(rest_x), int(dy + dh))
            # screen edge + strip
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(41, 241, 255, 215) if dark else QColor(10, 166, 201, 225))
            p.drawRoundedRect(QRectF(dx + 6, dy + dh * 0.22, 3, dh * 0.56), 1.5, 1.5)
            # sliding window
            hidden_x = dx - win_w - 6
            wx = hidden_x + (rest_x - hidden_x) * e
            wy = dy + (dh - win_h) / 2.0
            p.setPen(QPen(c_win_border, 1.4))
            p.setBrush(c_win)
            p.drawRoundedRect(QRectF(wx, wy, win_w, win_h), 7, 7)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(41, 241, 255, 195) if dark else QColor(10, 166, 201, 205))
            p.drawRoundedRect(QRectF(wx + 11, wy + 9, win_w * 0.34, 5), 2.5, 2.5)
            p.setBrush(QColor(255, 255, 255, 58) if dark else QColor(0, 0, 0, 42))
            for i in range(3):
                p.drawRoundedRect(QRectF(wx + 11, wy + 25 + i * 11, win_w - 22 - i * 22, 4.5), 2.2, 2.2)
            p.restore()
            # captions
            f_small = QFont("Microsoft YaHei UI", 8)
            p.setFont(f_small)
            p.setPen(c_text)
            fm = p.fontMetrics()
            p.drawText(QRect(int(dx + 12), int(dy + 5), int(dw - 24), fm.height()), Qt.AlignLeft | Qt.AlignTop,
                       "弹出效果预览 · 循环")
            dur = "动画时长 %d ms" % int(round(self._dur * 1000))
            p.drawText(QRect(int(dx + 12), int(dy + 5), int(dw - 24), fm.height()), Qt.AlignRight | Qt.AlignTop, dur)
        p.end()


class CurveEditor(QWidget):
    """AE / CSS-style cubic-bezier editor: drag the two control points.

    Horizontal axis = time (0..1), vertical axis = progress (-0.5..1.5) so the
    handles can be pulled above 1 to make an overshoot / bounce curve.
    """

    changed = Signal()
    Y_MIN = -0.5
    Y_MAX = 1.5

    def __init__(self, parent=None):
        super().__init__(parent)
        self.p1 = [0.33, 1.0]
        self.p2 = [0.68, 1.0]
        self._drag = None
        self._hover = None
        self._t0 = time.perf_counter()
        self._dur = 0.45
        self._pause = 0.35
        self.setMinimumSize(340, 340)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self.update)

    def showEvent(self, e):
        self._t0 = time.perf_counter()
        self._timer.start()
        super().showEvent(e)

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)

    def set_points(self, p1, p2):
        try:
            self.p1 = [max(0.0, min(1.0, float(p1[0]))), max(self.Y_MIN, min(self.Y_MAX, float(p1[1])))]
            self.p2 = [max(0.0, min(1.0, float(p2[0]))), max(self.Y_MIN, min(self.Y_MAX, float(p2[1])))]
        except Exception:
            pass
        self._t0 = time.perf_counter()
        self.update()

    def points(self):
        return list(self.p1), list(self.p2)

    def _plot(self):
        m = 34.0
        return QRectF(m, m, max(10.0, self.width() - 2 * m), max(10.0, self.height() - 2 * m))

    def _to_px(self, pt):
        r = self._plot()
        x = r.left() + pt[0] * r.width()
        y = r.bottom() - (pt[1] - self.Y_MIN) / (self.Y_MAX - self.Y_MIN) * r.height()
        return x, y

    def _from_px(self, x, y):
        r = self._plot()
        tx = (x - r.left()) / r.width()
        ty = self.Y_MIN + (r.bottom() - y) / r.height() * (self.Y_MAX - self.Y_MIN)
        return max(0.0, min(1.0, tx)), max(self.Y_MIN, min(self.Y_MAX, ty))

    def _hit(self, pos):
        for name in ("p1", "p2"):
            hx, hy = self._to_px(getattr(self, name))
            if (hx - pos.x()) ** 2 + (hy - pos.y()) ** 2 <= 14.0 ** 2:
                return name
        return None

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = self._hit(e.position())
            if self._drag:
                self.setCursor(Qt.ClosedHandCursor)
                self.update()

    def mouseMoveEvent(self, e):
        if self._drag:
            tx, ty = self._from_px(e.position().x(), e.position().y())
            setattr(self, self._drag, [round(tx, 3), round(ty, 3)])
            self._t0 = time.perf_counter()
            self.changed.emit()
            self.update()
        else:
            h = self._hit(e.position())
            self.setCursor(Qt.OpenHandCursor if h else Qt.ArrowCursor)
            if h != self._hover:
                self._hover = h
                self.update()

    def mouseReleaseEvent(self, e):
        if self._drag:
            self._drag = None
            self.setCursor(Qt.OpenHandCursor if self._hit(e.position()) else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, e):
        self._hover = None
        self.setCursor(Qt.ArrowCursor)
        self.update()
        super().leaveEvent(e)

    def _phase(self):
        now = time.perf_counter()
        cyc = self._dur + self._pause
        el = now - self._t0
        if el >= cyc:
            self._t0 = now
            el = 0.0
        return min(1.0, el / self._dur)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        dark = bool(isDarkTheme())
        c_bg = QColor(255, 255, 255, 12) if dark else QColor(0, 0, 0, 8)
        c_border = QColor(255, 255, 255, 28) if dark else QColor(0, 0, 0, 26)
        c_grid = QColor(255, 255, 255, 22) if dark else QColor(0, 0, 0, 20)
        c_ref = QColor(255, 255, 255, 80) if dark else QColor(0, 0, 0, 80)
        c_text = QColor(255, 255, 255, 150) if dark else QColor(0, 0, 0, 140)
        c_cyan = QColor("#29F1FF") if dark else QColor("#0AA6C9")

        p.setPen(QPen(c_border, 1.0))
        p.setBrush(c_bg)
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), 10, 10)

        r = self._plot()
        # grid
        p.setPen(QPen(c_grid, 1.0, Qt.DashLine))
        for i in range(1, 4):
            gx = r.left() + r.width() * i / 4.0
            p.drawLine(QPointF(gx, r.top()), QPointF(gx, r.bottom()))
        for v in (-0.5, 0.0, 0.5, 1.0, 1.5):
            gy = self._to_px((0.0, v))[1]
            p.drawLine(QPointF(r.left(), gy), QPointF(r.right(), gy))
        # 0 / 1 value lines
        p.setPen(QPen(c_ref, 1.0, Qt.DashLine))
        for v in (0.0, 1.0):
            gy = self._to_px((0.0, v))[1]
            p.drawLine(QPointF(r.left(), gy), QPointF(r.right(), gy))
        # linear reference diagonal
        p.setPen(QPen(c_ref, 1.0, Qt.DotLine))
        x0, y0 = self._to_px((0.0, 0.0))
        x1, y1 = self._to_px((1.0, 1.0))
        p.drawLine(QPointF(x0, y0), QPointF(x1, y1))
        # curve
        fn = custom_ease(self.p1, self.p2)
        path = QPainterPath()
        for i in range(97):
            tv = i / 96.0
            px_, py_ = self._to_px((tv, fn(tv)))
            if i == 0:
                path.moveTo(px_, py_)
            else:
                path.lineTo(px_, py_)
        p.setPen(QPen(c_cyan, 2.4))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        # handle lines (from the curve's start / end points)
        for name, base in (("p1", (0.0, 0.0)), ("p2", (1.0, 1.0))):
            bx, by = self._to_px(base)
            hx, hy = self._to_px(getattr(self, name))
            p.setPen(QPen(QColor(c_cyan.red(), c_cyan.green(), c_cyan.blue(), 150), 1.4))
            p.drawLine(QPointF(bx, by), QPointF(hx, hy))
        # moving dot
        tv = self._phase()
        dx_, dy_ = self._to_px((tv, fn(tv)))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 235))
        p.drawEllipse(QPointF(dx_, dy_), 3.4, 3.4)
        # handles
        for name in ("p1", "p2"):
            hx, hy = self._to_px(getattr(self, name))
            active = (self._drag == name) or (self._drag is None and self._hover == name)
            p.setPen(QPen(QColor(255, 255, 255, 230) if active else c_cyan, 2.0))
            p.setBrush(QColor(41, 241, 255, 230) if dark else QColor(10, 166, 201, 230))
            rr = 8.5 if active else 6.5
            p.drawEllipse(QPointF(hx, hy), rr, rr)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 240))
            p.drawEllipse(QPointF(hx, hy), 2.2, 2.2)
        # labels
        f_small = QFont("Microsoft YaHei UI", 8)
        p.setFont(f_small)
        p.setPen(c_text)
        fm = p.fontMetrics()
        y_one = self._to_px((0.0, 1.0))[1]
        y_zero = self._to_px((0.0, 0.0))[1]
        p.drawText(QRectF(2, y_one - fm.height() / 2.0, 28, fm.height()), Qt.AlignRight | Qt.AlignVCenter, "1")
        p.drawText(QRectF(2, y_zero - fm.height() / 2.0, 28, fm.height()), Qt.AlignRight | Qt.AlignVCenter, "0")
        p.drawText(QRectF(r.left(), h - 27, r.width(), 20), Qt.AlignRight | Qt.AlignVCenter, "时间 →")
        p.drawText(QRectF(r.left(), 7, r.width(), 20), Qt.AlignLeft | Qt.AlignVCenter, "进度 ↑（可超出 0~1 做回弹）")
        p.end()


class CurveDialog(MessageBoxBase):
    """Manage user-defined reveal curves: add / duplicate / rename / delete and
    drag the cubic-bezier handles of each curve."""

    def __init__(self, curves, parent=None, duration_ms=230):
        super().__init__(parent)
        self._items = []
        for e in curves or []:
            try:
                self._items.append({
                    "id": str(e["id"]),
                    "name": str(e.get("name") or ""),
                    "p1": [float(e["p1"][0]), float(e["p1"][1])],
                    "p2": [float(e["p2"][0]), float(e["p2"][1])],
                })
            except Exception:
                continue
        self._cur = -1
        self._loading = False

        self.titleLabel = SubtitleLabel("自定义弹出曲线", self)
        self.viewLayout.addWidget(self.titleLabel)
        hint = mute_label(
            CaptionLabel(
                "拖动曲线两端的两个圆点调整缓动（类似 AE 图表编辑器）：横向 0~1 是时间，纵向是进度，超过 1 会让窗口冲过头再回来。"
                "可新建多条曲线并分别命名，保存后在「弹出曲线」下拉框里选择",
                self,
            )
        )
        hint.setWordWrap(True)
        self.viewLayout.addWidget(hint)

        body = QHBoxLayout()
        body.setSpacing(16)

        left = QVBoxLayout()
        left.setSpacing(8)
        self.list = ListWidget(self)
        self.list.setFixedWidth(196)
        self.list.setMinimumHeight(330)
        self.list.currentRowChanged.connect(self._on_row)
        left.addWidget(self.list)
        btns = QHBoxLayout()
        btns.setSpacing(6)
        self.btn_add = PushButton("新建", self)
        self.btn_dup = PushButton("复制", self)
        self.btn_del = PushButton("删除", self)
        self.btn_add.clicked.connect(self._on_add)
        self.btn_dup.clicked.connect(self._on_dup)
        self.btn_del.clicked.connect(self._on_del)
        for b in (self.btn_add, self.btn_dup, self.btn_del):
            b.setFixedWidth(62)
            btns.addWidget(b)
        left.addLayout(btns)
        body.addLayout(left)

        right = QVBoxLayout()
        right.setSpacing(6)
        name_row = QHBoxLayout()
        name_row.setSpacing(8)
        name_row.addWidget(BodyLabel("名称", self))
        self.edit_name = LineEdit(self)
        self.edit_name.setPlaceholderText("给这条曲线起个名字")
        self.edit_name.setMaxLength(24)
        self.edit_name.textEdited.connect(self._on_name)
        name_row.addWidget(self.edit_name, 1)
        right.addLayout(name_row)
        self.editor = CurveEditor(self)
        self.editor.changed.connect(self._on_points)
        right.addWidget(self.editor, 1)
        self.lbl_readout = mute_label(CaptionLabel("", self))
        right.addWidget(self.lbl_readout)
        body.addLayout(right, 1)
        self.viewLayout.addLayout(body)

        self.yesButton.setText("保存")
        self.cancelButton.setText("取消")
        self.widget.setMinimumWidth(680)

        self._reload_list()
        if self._items:
            self.list.setCurrentRow(0)
            self._select(0)
        else:
            self._select(-1)

    # ------------------------------------------------------------ list
    def _reload_list(self, select=None):
        self._loading = True
        self.list.clear()
        for e in self._items:
            it = QListWidgetItem(e["name"] or "未命名")
            it.setSizeHint(QSize(0, 36))
            self.list.addItem(it)
        if select is not None and 0 <= select < len(self._items):
            self.list.setCurrentRow(select)
        self._loading = False

    def _on_row(self, row):
        if self._loading:
            return
        self._select(row)

    def _select(self, idx):
        if idx < 0 or idx >= len(self._items):
            self._cur = -1
            self._set_enabled_ui(False)
            return
        self._cur = idx
        e = self._items[idx]
        self._loading = True
        self.edit_name.setText(e["name"])
        self.editor.set_points(e["p1"], e["p2"])
        self._loading = False
        self._set_enabled_ui(True)
        self._update_readout()

    def _set_enabled_ui(self, on):
        self.edit_name.setEnabled(on)
        self.editor.setEnabled(on)
        self.btn_dup.setEnabled(on)
        self.btn_del.setEnabled(on)
        if not on:
            self.edit_name.setText("")
        self._update_readout()

    def _update_readout(self):
        if self._cur < 0 or self._cur >= len(self._items):
            self.lbl_readout.setText("还没有自定义曲线，点「新建」创建一条")
            return
        e = self._items[self._cur]
        self.lbl_readout.setText(
            "cubic-bezier(%.2f, %.2f, %.2f, %.2f)   ·   横向 0~1 = 时间，纵向 = 进度（>1 表示冲过头）"
            % (e["p1"][0], e["p1"][1], e["p2"][0], e["p2"][1])
        )

    # ------------------------------------------------------------ edit
    def _on_points(self):
        if self._loading or self._cur < 0 or self._cur >= len(self._items):
            return
        p1, p2 = self.editor.points()
        self._items[self._cur]["p1"] = p1
        self._items[self._cur]["p2"] = p2
        self._update_readout()

    def _on_name(self, text):
        if self._loading or self._cur < 0 or self._cur >= len(self._items):
            return
        self._items[self._cur]["name"] = (text or "").strip()[:24]
        it = self.list.item(self._cur)
        if it is not None:
            it.setText(self._items[self._cur]["name"] or "未命名")

    def _new_id(self):
        used = {e["id"] for e in self._items}
        n = len(self._items) + 1
        cid = "c%d" % n
        while cid in used:
            n += 1
            cid = "c%d" % n
        return cid, n

    def _on_add(self):
        cid, n = self._new_id()
        names = {e["name"] for e in self._items}
        nm = "自定义曲线 %d" % n
        while nm in names:
            n += 1
            nm = "自定义曲线 %d" % n
        self._items.append({
            "id": cid, "name": nm,
            "p1": [CUSTOM_DEFAULT_P1[0], CUSTOM_DEFAULT_P1[1]],
            "p2": [CUSTOM_DEFAULT_P2[0], CUSTOM_DEFAULT_P2[1]],
        })
        self._reload_list(len(self._items) - 1)
        self._select(len(self._items) - 1)

    def _on_dup(self):
        if self._cur < 0 or self._cur >= len(self._items):
            return
        src = self._items[self._cur]
        cid, _ = self._new_id()
        base = (src["name"] or "自定义曲线").strip()
        names = {e["name"] for e in self._items}
        nm = (base + " 副本")[:24]
        k = 2
        while nm in names:
            nm = ("%s 副本%d" % (base, k))[:24]
            k += 1
        self._items.append({"id": cid, "name": nm, "p1": list(src["p1"]), "p2": list(src["p2"])})
        self._reload_list(len(self._items) - 1)
        self._select(len(self._items) - 1)

    def _on_del(self):
        if self._cur < 0 or self._cur >= len(self._items):
            return
        del self._items[self._cur]
        if self._items:
            idx = min(self._cur, len(self._items) - 1)
            self._reload_list(idx)
            self._select(idx)
        else:
            self._reload_list()
            self._select(-1)

    # ------------------------------------------------------------ result
    def validate(self):
        return True

    def result_curves(self):
        """Return (custom_curves list, selected "custom:<id>" or None)."""
        out = []
        used = set()
        for i, e in enumerate(self._items):
            cid = e["id"] if e["id"] not in used else "c%d" % (i + 1)
            while cid in used:
                cid += "x"
            used.add(cid)
            name = (e["name"] or "").strip()[:24] or ("自定义曲线 %d" % (i + 1))
            p1, p2 = e["p1"], e["p2"]
            out.append({
                "id": cid, "name": name,
                "p1": [round(max(0.0, min(1.0, p1[0])), 3), round(max(-0.5, min(1.5, p1[1])), 3)],
                "p2": [round(max(0.0, min(1.0, p2[0])), 3), round(max(-0.5, min(1.5, p2[1])), 3)],
            })
        sel = None
        if 0 <= self._cur < len(self._items):
            sel = "custom:" + out[self._cur]["id"]
        return out, sel
