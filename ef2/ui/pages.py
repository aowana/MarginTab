"""Settings pages for MarginTab."""

import os
import sys

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout
from qfluentwidgets import (
    ScrollArea, TitleLabel, SubtitleLabel, BodyLabel, CaptionLabel, SwitchButton,
    CheckBox, SpinBox, PushButton, TransparentToolButton,
    HyperlinkCard, ComboBox, FluentIcon as FIF,
)

from .. import __version__ as APP_VERSION
from .. import config as C
from ..apps import running_apps
from ..easing import REVEAL_CURVES, REVEAL_CURVE_IDS
from .widgets import (
    Card, Row, HotkeyEdit, AppRow, AppPickerDialog, clear_layout,
    icon_for_exe, pretty_hotkey, mute_label, CurvePreview, CurveDialog,
    DesktopStripEditor, ColorField, auto_strip_color,
)

EDGE_LABELS = {"left": "左侧", "right": "右侧", "top": "顶部", "bottom": "底部"}
EDGE_ORDER = ["left", "right", "top", "bottom"]
LEN_MODE_KEYS = ["custom", "full", "window", "none"]
LEN_MODE_LABELS = ["自定义", "满屏", "窗口高度", "隐藏"]
ALIGN_KEYS = ["window", "start", "center", "end", "custom"]
ALIGN_LABELS = ["跟随窗口（默认）", "靠上 / 靠左", "居中", "靠下 / 靠右", "自定义位置（可拖动）"]
COLOR_MODE_KEYS = ["fixed", "auto"]
COLOR_MODE_LABELS = ["自定义颜色（使用我的颜色）", "跟随软件图标（自动取色）"]
APPCOLOR_MODE_KEYS = ["color", "auto"]
APPCOLOR_MODE_LABELS = ["自定义颜色", "自动（图标主色）"]

HOTKEY_META = [
    ("dock_left", "停靠到屏幕左侧 / 取消", "把当前窗口收到屏幕左边缘；对已停靠的同一窗口再按一次则取消停靠"),
    ("dock_right", "停靠到屏幕右侧 / 取消", "把当前窗口收到屏幕右边缘；对已停靠的同一窗口再按一次则取消停靠"),
    ("dock_top", "停靠到屏幕顶部 / 取消", "把当前窗口收到屏幕顶部；对已停靠的同一窗口再按一次则取消停靠"),
    ("dock_bottom", "停靠到屏幕底部 / 取消", "把当前窗口收到屏幕底部；对已停靠的同一窗口再按一次则取消停靠"),
    ("undock", "取消停靠", "把当前窗口从边缘释放，并还原到停靠前的位置和大小"),
    ("pin_toggle", "置顶 / 取消置顶", "切换当前窗口的“始终置顶”状态，屏幕中间会显示当前状态"),
    ("show_all", "显示所有收起的窗口", "临时唤出全部已收起的窗口"),
]


class Page(ScrollArea):
    def __init__(self, win, parent=None):
        super().__init__(parent)
        self.win = win
        self.view = QWidget()
        self.view.setObjectName("efPage")
        self.vbox = QVBoxLayout(self.view)
        self.vbox.setContentsMargins(36, 28, 36, 32)
        self.vbox.setSpacing(14)
        self.vbox.setAlignment(Qt.AlignTop)
        self.setWidget(self.view)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.enableTransparentBackground()
        self._loading = False

    def header(self, title, subtitle=None):
        self.vbox.addWidget(TitleLabel(title, self))
        if subtitle:
            s = mute_label(CaptionLabel(subtitle, self))
            s.setWordWrap(True)
            self.vbox.addWidget(s)

    def reload(self):
        pass


# --------------------------------------------------------------------- Dock
class DockPage(Page):
    def __init__(self, win):
        super().__init__(win)
        self._loading = True
        self._app = None
        self.header(
            "贴边隐藏",
            "先选择一个运行中的应用贴靠，再调整这个软件专属的细条颜色 / 不透明度 / 长度 / 位置与厚度；修改后立即生效",
        )

        # -- basic switches
        self.card_basic = Card("基本")
        self.sw_fs = SwitchButton(self)
        self.sw_fs.setOnText("开启")
        self.sw_fs.setOffText("关闭")
        self.sw_fs.checkedChanged.connect(lambda v: self._set("fullscreen_guard", bool(v)))
        self.card_basic.add(
            Row("全屏应用时暂停唤出", "玩游戏或看全屏视频时，鼠标碰到屏幕边缘不会把收起的窗口拉出来", self.sw_fs)
        )
        self.vbox.addWidget(self.card_basic)

        # -- edges
        self.card_edges = Card("停靠边缘", "允许通过快捷键把窗口收到哪些边缘")
        row = QHBoxLayout()
        row.setSpacing(24)
        self.cb_edges = {}
        for edge, text in (("left", "左侧"), ("right", "右侧"), ("top", "顶部"), ("bottom", "底部")):
            cb = CheckBox(text, self)
            cb.stateChanged.connect(lambda _s, e=edge, c=cb: self._set_edge(e, c.isChecked()))
            self.cb_edges[edge] = cb
            row.addWidget(cb)
        row.addStretch(1)
        self.card_edges.add_layout(row)
        self.vbox.addWidget(self.card_edges)

        # -- docked apps: pick a running app first, its settings show below
        self.card_apps = Card(
            "贴边应用",
            "先选择要贴靠的应用：点下面「选择运行中的应用贴靠…」从正在运行的应用里选一个，它的窗口会立刻贴靠到屏幕边缘；选中应用后在下方调整该软件专属的设置。点右侧 × 可移出",
        )
        self.app_layout = QVBoxLayout()
        self.app_layout.setSpacing(6)
        self._app_rows = {}
        self.card_apps.add_layout(self.app_layout)
        row_pick = QHBoxLayout()
        row_pick.setSpacing(10)
        self.btn_pick_app = PushButton("选择运行中的应用贴靠…", self)
        self.btn_pick_app.setIcon(FIF.ADD)
        self.btn_pick_app.clicked.connect(self._pick_app)
        row_pick.addWidget(self.btn_pick_app)
        row_pick.addStretch(1)
        self.card_apps.add_layout(row_pick)
        self.vbox.addWidget(self.card_apps)

        # -- per-app settings (only visible after an app is selected)
        self.card_detail = Card(None)
        self.lbl_detail_title = SubtitleLabel("应用设置", self)
        self.card_detail.add(self.lbl_detail_title)

        self.cb_app_color_mode = ComboBox(self)
        self.cb_app_color_mode.addItems(APPCOLOR_MODE_LABELS)
        self.cb_app_color_mode.setFixedWidth(150)
        self.cb_app_color_mode.activated.connect(self._on_app_color_mode)
        self.btn_app_color = ColorField(QColor("#29F1FF"), "细条颜色", self, width=132)
        self.btn_app_color.colorChanged.connect(self._on_app_color_pick)
        self.card_detail.add(
            Row(
                "细条颜色",
                "只作用于这个软件停靠后显示的细条：「自定义颜色」用右侧色块选的颜色；「自动（图标主色）」按该软件图标的主色自动生成柔和的颜色",
                [self.cb_app_color_mode, self.btn_app_color],
            )
        )

        self.sp_opacity = self._spin(10, 100, "%", 150)
        self.sp_opacity.valueChanged.connect(self._on_app_opacity)
        self.card_detail.add(
            Row("细条不透明度", "100% 为完全不透明，数值越低越通透；只作用于这个软件", self.sp_opacity)
        )

        self.cb_len_mode = ComboBox(self)
        self.cb_len_mode.addItems(LEN_MODE_LABELS)
        self.cb_len_mode.setFixedWidth(150)
        self.cb_len_mode.activated.connect(self._on_len_mode)
        self.card_detail.add(
            Row(
                "细条长度模式",
                "满屏 = 铺满整条屏幕边；窗口高度 = 与窗口贴边一边等长；隐藏 = 不显示细条；自定义 = 使用「在桌面上调整…」拖出来的位置与长度",
                self.cb_len_mode,
            )
        )

        self.btn_desktop_pos = PushButton("在桌面上调整…", self)
        self.btn_desktop_pos.setIcon(FIF.VIEW)
        self.btn_desktop_pos.setToolTip(
            "在真实桌面上直接调整这个软件的细条：可切换左 / 右 / 上 / 下边缘，拖动细条改位置与长度，拖内侧把手改厚度（Esc 完成）"
        )
        self.btn_desktop_pos.clicked.connect(self._open_desktop_editor)
        self.card_detail.add(
            Row(
                "细条位置、长度与厚度",
                "点右侧「在桌面上调整…」直接在桌面边缘拖动真实细条：顶部按钮切换要调整的边（左 / 右 / 上 / 下），拖动细条改位置、拖两端改长度、拖细条内侧的小把手改厚度；只作用于这个软件",
                self.btn_desktop_pos,
            )
        )
        self.lbl_edge_summary = mute_label(CaptionLabel("", self))
        self.lbl_edge_summary.setWordWrap(True)
        self.card_detail.add(self.lbl_edge_summary)

        self.sw_taskbar = SwitchButton(self)
        self.sw_taskbar.setOnText("开启")
        self.sw_taskbar.setOffText("关闭")
        self.sw_taskbar.checkedChanged.connect(self._on_taskbar_switch)
        self.card_detail.add(
            Row(
                "在下方任务栏隐藏该软件",
                "开启后，这个软件的窗口不在屏幕下方的任务栏显示按钮（仍可用边缘细条唤出；退出 MarginTab 时自动恢复）；关闭后恢复显示任务栏按钮",
                self.sw_taskbar,
            )
        )
        self.card_detail.setVisible(False)
        self.vbox.addWidget(self.card_detail)

        # -- hide / reveal
        self.card_hide = Card("收起与唤出")
        self.sp_zone = self._spin(4, 80, "px", 170)
        self.sp_zone.valueChanged.connect(lambda v: self._set("reveal_zone", int(v)))
        self.card_hide.add(Row("鼠标唤出热区", "鼠标进入屏幕边缘多宽的范围就滑出窗口", self.sp_zone))
        self.sp_delay = self._spin(0, 3000, "ms", 170, step=20)
        self.sp_delay.valueChanged.connect(lambda v: self._set("hide_delay_ms", int(v)))
        self.card_hide.add(Row("移开后延迟收起", "鼠标移出窗口后，等这么久再滑走（窗口在前台时也会收起）", self.sp_delay))
        self.sp_anim = self._spin(50, 1000, "ms", 170, step=10)
        self.sp_anim.valueChanged.connect(lambda v: self._set("animation_ms", int(v)))
        self.card_hide.add(Row("动画时长", "滑出 / 收回一次动画的时间", self.sp_anim))
        self.cb_curve = ComboBox(self)
        self.cb_curve.setFixedWidth(210)
        self.cb_curve.activated.connect(self._on_curve_changed)
        self._curve_ids = []
        self.btn_curve_mgr = PushButton("自定义…", self)
        self.btn_curve_mgr.setIcon(FIF.EDIT)
        self.btn_curve_mgr.setFixedWidth(112)
        self.btn_curve_mgr.setToolTip("新建、编辑、复制、删除自定义弹出曲线（可添加多条）")
        self.btn_curve_mgr.clicked.connect(self._on_manage_curves)
        self.card_hide.add(
            Row(
                "弹出曲线",
                "窗口从屏幕边缘弹出时的缓动曲线（类似 AE 图表编辑器里的曲线，含回弹 / 弹簧 / 弹跳等）；点「自定义…」可自己拖控制点新建多条曲线；选中后下方会画出曲线并循环演示",
                [self.cb_curve, self.btn_curve_mgr],
            )
        )
        self.curve_preview = CurvePreview(self)
        self.card_hide.add(self.curve_preview)
        self.sp_anim.valueChanged.connect(lambda v: self.curve_preview.set_duration(int(v)))
        self.sw_keep = SwitchButton(self)
        self.sw_keep.setOnText("开启")
        self.sw_keep.setOffText("关闭")
        self.sw_keep.checkedChanged.connect(lambda v: self._set("keep_position", bool(v)))
        self.card_hide.add(
            Row(
                "展开时回到停靠前的位置",
                "收起后再展开时窗口回到停靠前的位置，不会跳到屏幕边缘（适合超宽屏）；鼠标移到窗口上后再移出窗口就会收起，屏幕边缘到窗口之间的空隙不算窗口的一部分",
                self.sw_keep,
            )
        )
        self.vbox.addWidget(self.card_hide)

        # -- drag docking (works together with Windows Snap)
        self.card_drag = Card(
            "拖拽停靠（可选）",
            "默认关闭。开启后与 Windows 自带分屏共存：鼠标碰到屏幕最边缘触发系统分屏，稍微往里松手触发 MarginTab 停靠",
        )
        self.sw_drag = SwitchButton(self)
        self.sw_drag.setOnText("开启")
        self.sw_drag.setOffText("关闭")
        self.sw_drag.checkedChanged.connect(lambda v: self._set("auto_dock_drag", bool(v)))
        self.card_drag.add(Row("拖动窗口到边缘松手时自动停靠", "鼠标在最外侧「系统分屏保留区」内松手时不会停靠，交给 Windows 分屏", self.sw_drag))
        self.sp_guard = self._spin(0, 60, "px", 170)
        self.sp_guard.valueChanged.connect(self._on_guard_changed)
        self.sp_guard.editingFinished.connect(self._preview_magnet)
        self.card_drag.add(
            Row(
                "系统分屏保留区",
                "屏幕最外侧留出这么宽不触发贴靠，留给 Windows 自带分屏（Win10 分屏要鼠标碰到屏幕最边缘才触发，默认 6px 即可）",
                self.sp_guard,
            )
        )
        self.sp_magnet = self._spin(10, 300, "px", 170)
        self.sp_magnet.valueChanged.connect(self._on_magnet_changed)
        self.sp_magnet.editingFinished.connect(self._preview_magnet)
        self._magnet_timer = QTimer(self)
        self._magnet_timer.setSingleShot(True)
        self._magnet_timer.setInterval(320)
        self._magnet_timer.timeout.connect(self._preview_magnet)
        self.btn_magnet_preview = PushButton("预览", self)
        self.btn_magnet_preview.setIcon(FIF.VIEW)
        self.btn_magnet_preview.setFixedWidth(86)
        self.btn_magnet_preview.setToolTip("在屏幕上高亮显示磁吸距离和系统分屏保留区的实际范围")
        self.btn_magnet_preview.clicked.connect(self._preview_magnet)
        self.card_drag.add(
            Row("磁吸距离", "松手时窗口边缘（或鼠标）离屏幕边小于这个距离就会停靠，不含最外侧的系统分屏保留区；输入完成后会在屏幕上预览实际范围", [self.btn_magnet_preview, self.sp_magnet])
        )
        self.sp_edge_pct = self._spin(0, 50, "%", 170)
        self.sp_edge_pct.valueChanged.connect(lambda v: self._set("edge_switch_pct", int(v)))
        self.card_drag.add(
            Row(
                "已停靠窗口拖动换边阈值",
                "拖动已停靠的窗口调整位置时，窗口中心越过屏幕中线超过屏幕宽度的这个比例，停靠边才换到更近的一侧；数值越大越不容易换边，0 = 一过中线就换（缩放窗口始终不换边）",
                self.sp_edge_pct,
            )
        )
        self.vbox.addWidget(self.card_drag)

        # desktop overlay editor state
        self._desktop_editor = None
        self._desktop_edge = "left"
        self._desktop_timer = QTimer(self)
        self._desktop_timer.setSingleShot(True)
        self._desktop_timer.setInterval(60)
        self._desktop_timer.timeout.connect(self._apply_desktop)
        self._pending_desktop = None
        self._pending_thick = None
        self._applying_desktop = False
        self._loading = False

    def _spin(self, lo, hi, suffix, width, step=1):
        sb = SpinBox(self)
        sb.setRange(lo, hi)
        sb.setSingleStep(step)
        if suffix:
            sb.setSuffix(" " + suffix)
        sb.setFixedWidth(width)
        return sb

    def _set(self, key, value):
        if self._loading:
            return
        self.win.update_dock(key, value)

    def _set_edge(self, edge, on):
        if self._loading:
            return
        self.win.update_edge(edge, on)

    # -------------------------------------------------- selected app helpers
    def _ensure_app(self):
        entries = []
        for e in self.win.cfg.get("auto_dock", []) or []:
            if isinstance(e, dict):
                p = (e.get("process") or "").lower()
                if p:
                    entries.append(p)
        if self._app and self._app in entries:
            return self._app
        self._app = entries[0] if entries else None
        return self._app

    def _exe_for(self, proc):
        pl = (proc or "").lower()
        if not pl:
            return ""
        for e in self.win.cfg.get("auto_dock", []) or []:
            if isinstance(e, dict) and (e.get("process") or "").lower() == pl and e.get("exe"):
                return e["exe"]
        try:
            for a in running_apps():
                if a["process"].lower() == pl:
                    return a.get("exe", "")
        except Exception:
            pass
        return ""

    def _app_style(self, proc=None):
        proc = (proc or self._app or "").lower()
        d = self.win.cfg["dock"]
        styles = d.get("app_styles") or {}
        st = styles.get(proc) if isinstance(styles, dict) else None
        return st if isinstance(st, dict) else {}

    def _effective_edge(self, proc, edge):
        d = self.win.cfg["dock"]
        ep = d.get("edge_pos")
        e = ep.get(edge) if isinstance(ep, dict) else None
        if not isinstance(e, dict):
            e = {}
        al = e.get("align", d.get("strip_align", "window"))
        if al not in ALIGN_KEYS:
            al = "window"
        try:
            off = max(0, min(8000, int(e.get("offset", d.get("strip_offset", 0)))))
        except (TypeError, ValueError):
            off = 0
        try:
            ln = max(40, min(3000, int(e.get("length", d.get("strip_length", 200)))))
        except (TypeError, ValueError):
            ln = 200
        aep = self._app_style(proc).get("edge_pos")
        ae = aep.get(edge) if isinstance(aep, dict) else None
        if isinstance(ae, dict):
            a2 = ae.get("align", al)
            if a2 in ALIGN_KEYS:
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

    def _app_edge(self, proc=None):
        proc = (proc or self._app or "").lower()
        return C.auto_dock_edge(self.win.cfg, proc) or "left"

    def _effective_opacity(self, proc):
        d = self.win.cfg["dock"]
        st = self._app_style(proc)
        try:
            return max(10, min(100, int(st.get("strip_opacity", d.get("strip_opacity", 95)))))
        except (TypeError, ValueError):
            return 95

    def _effective_thickness(self, proc):
        d = self.win.cfg["dock"]
        st = self._app_style(proc)
        try:
            return max(4, min(40, int(st.get("visible_pixels", d.get("visible_pixels", 8)))))
        except (TypeError, ValueError):
            return 8

    def _effective_len_mode(self, proc):
        d = self.win.cfg["dock"]
        st = self._app_style(proc)
        mode = st.get("strip_length_mode", d.get("strip_length_mode", "custom"))
        return mode if mode in LEN_MODE_KEYS else "custom"

    def _effective_color_mode(self, proc):
        d = self.win.cfg["dock"]
        val = (d.get("app_colors") or {}).get((proc or "").lower())
        if isinstance(val, str):
            v = val.strip()
            if v.lower() == "auto":
                return "auto"
            if QColor(v).isValid():
                return "color"
        return "auto" if d.get("strip_color_mode", "fixed") == "auto" else "color"

    def _effective_color(self, proc):
        d = self.win.cfg["dock"]
        default = QColor(d.get("strip_color", "#29F1FF"))
        if not default.isValid():
            default = QColor("#29F1FF")
        if self._effective_color_mode(proc) == "auto":
            exe = self._exe_for(proc)
            preview = auto_strip_color(exe) if exe else None
            col = QColor(preview) if preview else default
            return col if col.isValid() else default
        val = (d.get("app_colors") or {}).get((proc or "").lower())
        if isinstance(val, str) and val.strip().lower() != "auto" and QColor(val).isValid():
            return QColor(val)
        return default

    def _edge_summary(self, proc):
        edge = self._app_edge(proc)
        e = self._effective_edge(proc, edge)
        al = e["align"]
        pos_txt = ALIGN_LABELS[ALIGN_KEYS.index(al)] if al in ALIGN_KEYS else al
        mode = self._effective_len_mode(proc)
        return "当前停靠边缘：%s　·　长度模式：%s　·　位置：%s（起点 %d px，长度 %d px）　·　厚度 %d px　·　不透明度 %d%%" % (
            EDGE_LABELS.get(edge, edge),
            LEN_MODE_LABELS[LEN_MODE_KEYS.index(mode)],
            pos_txt,
            int(e["offset"]),
            int(e["length"]),
            self._effective_thickness(proc),
            self._effective_opacity(proc),
        )

    def _desktop_summary(self, proc):
        ed = self._desktop_editor
        if ed is None:
            return self._edge_summary(proc)
        edge = ed._edge
        return "正在调整这个软件的细条：%s　·　起点 %d px　·　长度 %d px　·　厚度 %d px　·　不透明度 %d%%　（点顶部按钮可切换左 / 右 / 上 / 下）" % (
            EDGE_LABELS.get(edge, edge),
            int(ed._offset),
            int(ed._length),
            int(ed._thick_px),
            self._effective_opacity(proc),
        )

    def _reload_app_list(self):
        clear_layout(self.app_layout)
        self._app_rows = {}
        entries = self.win.cfg.get("auto_dock", []) or []
        if not entries:
            self.app_layout.addWidget(
                mute_label(
                    CaptionLabel(
                        "还没有贴靠的应用。点下面「选择运行中的应用贴靠…」选择一个正在运行的应用，之后这里会显示它的专属设置。",
                        self,
                    )
                )
            )
            return
        exe_map = {}
        try:
            exe_map = {a["process"].lower(): a.get("exe", "") for a in running_apps()}
        except Exception:
            pass
        for e in entries:
            proc = e.get("process", "")
            pl = proc.lower()
            edge = e.get("edge", "left")
            cb = ComboBox(self)
            cb.addItems(["左侧", "右侧", "顶部", "底部"])
            cb.setCurrentIndex(EDGE_ORDER.index(edge) if edge in EDGE_ORDER else 0)
            cb.setFixedWidth(96)
            cb.setToolTip("这个软件打开 / 切到前台时自动停靠到哪条边")
            cb.activated.connect(lambda idx, p=proc: self.win.set_auto_dock_edge(p, EDGE_ORDER[idx]))
            t = TransparentToolButton(FIF.DELETE, self)
            t.setToolTip("移出贴边应用（取消停靠并恢复该软件的默认设置与任务栏按钮）")
            t.clicked.connect(lambda checked=False, p=proc: self.win.remove_auto_dock(p))
            exe = exe_map.get(pl) or e.get("exe", "")
            selected = (pl == (self._app or "").lower())
            sub = "%s  ·  停靠到%s" % (proc, EDGE_LABELS.get(edge, "左侧"))
            if selected:
                sub += "  ·  正在设置"
            row = AppRow(
                icon_for_exe(exe),
                os.path.splitext(proc)[0],
                sub,
                [cb, t],
                self,
                selectable=True,
                selected=selected,
            )
            row.clicked.connect(lambda p=pl: self._select_app(p))
            self._app_rows[pl] = row
            self.app_layout.addWidget(row)

    def _reload_app_detail(self):
        proc = (self._app or "").lower()
        if not proc:
            self.card_detail.setVisible(False)
            return
        self.card_detail.setVisible(True)
        d = self.win.cfg["dock"]
        st = self._app_style(proc)
        self.lbl_detail_title.setText("应用设置 · %s" % os.path.splitext(proc)[0])
        mode = self._effective_color_mode(proc)
        self.cb_app_color_mode.setCurrentIndex(1 if mode == "auto" else 0)
        self.btn_app_color.setColor(self._effective_color(proc))
        self.btn_app_color.setEnabled(mode != "auto")
        if mode == "auto":
            self.btn_app_color.setToolTip("自动模式下颜色由该软件图标的主色生成；切回「自定义颜色」后可手动选择")
        else:
            self.btn_app_color.setToolTip("这个软件停靠时细条使用的颜色（点击选择）")
        self.sp_opacity.setValue(self._effective_opacity(proc))
        lm = self._effective_len_mode(proc)
        self.cb_len_mode.setCurrentIndex(LEN_MODE_KEYS.index(lm))
        self.sw_taskbar.setChecked(bool(st.get("hide_taskbar", False)))
        self.lbl_edge_summary.setText(
            self._desktop_summary(proc) if self._desktop_editor is not None else self._edge_summary(proc)
        )

    def _select_app(self, proc):
        pl = (proc or "").lower()
        if not pl:
            return
        was = self._loading
        self._loading = True
        try:
            self._app = pl
            self._reload_app_list()
            self._reload_app_detail()
        finally:
            self._loading = was

    def refresh_apps(self):
        """Lightweight refresh of the app list / detail card (keeps the selection)."""
        was = self._loading
        self._loading = True
        try:
            self._ensure_app()
            if self._desktop_editor is None:
                self._reload_app_list()
            self._reload_app_detail()
        finally:
            self._loading = was

    def _pick_app(self):
        if self._loading:
            return
        apps = running_apps()
        if not apps:
            self.win.toast("提示", "没有找到正在运行的应用窗口")
            return
        dlg = AppPickerDialog(apps, self.win, title="选择要贴靠的应用")
        if dlg.exec():
            a = dlg.selected()
            if not a:
                return
            proc = a["process"]
            added = self.win.add_auto_dock(proc, a.get("name") or os.path.splitext(proc)[0], a.get("exe", ""))
            if added:
                self.win.add_app_color(proc, a.get("exe", ""), "auto")
                self._app = proc.lower()
                self.win.toast("已添加", "%s 已贴靠到屏幕左侧，可在下方调整它的专属设置" % proc)
            else:
                self._app = proc.lower()
                self.win.toast("提示", "%s 已在贴边应用列表中" % proc)
            self.refresh_apps()
            # dock the running windows of this app right away so the user sees
            # the strip immediately after picking it
            try:
                self.win.dock_process_now(proc, self._app_edge(proc))
            except Exception:
                pass

    def _on_app_color_mode(self, idx):
        if self._loading or not self._app:
            return
        mode = APPCOLOR_MODE_KEYS[idx] if 0 <= idx < len(APPCOLOR_MODE_KEYS) else "color"
        if mode == "auto":
            self.win.set_app_color(self._app, "auto")
            return
        d = self.win.cfg["dock"]
        val = (d.get("app_colors") or {}).get(self._app)
        if not (isinstance(val, str) and val.strip().lower() != "auto" and QColor(val).isValid()):
            col = QColor(d.get("strip_color", "#29F1FF"))
            if not col.isValid():
                col = QColor("#29F1FF")
            val = col.name().upper()
        self.win.set_app_color(self._app, val)

    def _on_app_color_pick(self, color):
        if self._loading or not self._app:
            return
        self.win.set_app_color(self._app, QColor(color).name().upper())

    def _on_app_opacity(self, v):
        if self._loading or not self._app:
            return
        self.win.set_app_style(self._app, {"strip_opacity": int(v)})

    def _on_len_mode(self, idx):
        if self._loading or not self._app:
            return
        mode = LEN_MODE_KEYS[idx] if 0 <= idx < len(LEN_MODE_KEYS) else "custom"
        self.win.set_app_style(self._app, {"strip_length_mode": mode})

    def _on_taskbar_switch(self, checked):
        if self._loading or not self._app:
            return
        self.win.set_app_style(self._app, {"hide_taskbar": bool(checked)})

    def _on_magnet_changed(self, v):
        if self._loading:
            return
        self.win.update_dock("magnet_distance", int(v))
        self._magnet_timer.start()

    def _on_guard_changed(self, v):
        if self._loading:
            return
        self.win.update_dock("snap_guard", int(v))
        self._magnet_timer.start()

    def _preview_magnet(self):
        if self._loading:
            return
        self._magnet_timer.stop()
        try:
            self.win.show_magnet_preview(int(self.sp_magnet.value()), int(self.sp_guard.value()))
        except Exception:
            pass

    def _curve_items(self):
        items = [(c, REVEAL_CURVES[c][0]) for c in REVEAL_CURVE_IDS]
        for e in self.win.cfg["dock"].get("custom_curves", []):
            try:
                items.append(("custom:" + str(e["id"]), "自定义：" + str(e.get("name") or e["id"])))
            except Exception:
                continue
        return items

    def _refresh_curve_combo(self, select=None):
        d = self.win.cfg["dock"]
        items = self._curve_items()
        self._curve_ids = [i for i, _ in items]
        was = self._loading
        self._loading = True
        self.cb_curve.clear()
        self.cb_curve.addItems([lbl for _, lbl in items])
        cid = select if select is not None else d.get("reveal_curve", "smooth")
        if cid not in self._curve_ids:
            cid = "smooth"
        self.cb_curve.setCurrentIndex(self._curve_ids.index(cid))
        self._loading = was
        self.curve_preview.set_curve(cid, int(self.sp_anim.value()), d.get("custom_curves", []))

    def _on_curve_changed(self, idx):
        if self._loading:
            return
        cid = self._curve_ids[idx] if 0 <= idx < len(self._curve_ids) else "smooth"
        self._set("reveal_curve", cid)
        d = self.win.cfg["dock"]
        self.curve_preview.set_curve(cid, int(self.sp_anim.value()), d.get("custom_curves", []))

    def _on_manage_curves(self):
        if self._loading:
            return
        d = self.win.cfg["dock"]
        dlg = CurveDialog(d.get("custom_curves", []), self.win, duration_ms=int(self.sp_anim.value()))
        if not dlg.exec():
            return
        customs, selected = dlg.result_curves()
        ids = {e["id"] for e in customs}
        cur = selected or d.get("reveal_curve", "smooth")
        if cur.startswith("custom:") and cur[7:] not in ids:
            cur = "smooth"
        elif not cur.startswith("custom:") and cur not in REVEAL_CURVES:
            cur = "smooth"
        self.win.update_dock_multi({"custom_curves": customs, "reveal_curve": cur})
        self._refresh_curve_combo(cur)

    # -------------------------------------------------- desktop overlay editor
    def _open_desktop_editor(self):
        if self._loading:
            return
        proc = (self._app or "").lower()
        if not proc:
            self.win.toast("提示", "请先在上方「贴边应用」里选择一个应用")
            return
        self._close_desktop_editor()
        d = self.win.cfg["dock"]
        edge = self._app_edge(proc)
        app_style = {
            "strip_opacity": self._effective_opacity(proc),
            "visible_pixels": self._effective_thickness(proc),
            "strip_length_mode": self._effective_len_mode(proc),
            "edge_pos": {e: self._effective_edge(proc, e) for e in EDGE_ORDER},
            "color": self._effective_color(proc).name().upper(),
        }
        self._desktop_edge = edge
        ed = DesktopStripEditor(d, self.win, edge=edge, app_style=app_style)
        ed.positionChanged.connect(self._on_desktop_pos)
        ed.thicknessChanged.connect(self._on_desktop_thick)
        ed.edgeChanged.connect(self._on_desktop_edge)
        ed.finished.connect(self._on_desktop_finished)
        self._desktop_editor = ed
        self._pending_desktop = None
        self._pending_thick = None
        ed.show_overlay()

    def _close_desktop_editor(self):
        ed = self._desktop_editor
        if ed is not None:
            # commit any pending position / thickness / edge change before
            # closing so nothing is lost when the overlay is closed from code
            self._desktop_timer.stop()
            self._apply_desktop(commit_edge=True)
        self._desktop_editor = None
        if ed is not None:
            for sig, slot in (
                (ed.positionChanged, self._on_desktop_pos),
                (ed.thicknessChanged, self._on_desktop_thick),
                (ed.edgeChanged, self._on_desktop_edge),
                (ed.finished, self._on_desktop_finished),
            ):
                try:
                    sig.disconnect(slot)
                except Exception:
                    pass
            try:
                ed.close()
            except Exception:
                pass

    def _update_detail_live(self):
        proc = self._app
        if not proc:
            return
        was = self._loading
        self._loading = True
        try:
            if self._pending_desktop:
                self.cb_len_mode.setCurrentIndex(LEN_MODE_KEYS.index("custom"))
            self.lbl_edge_summary.setText(self._desktop_summary(proc))
        finally:
            self._loading = was
        self._desktop_timer.start()

    def _on_desktop_pos(self, edge, off, length):
        if self._loading:
            return
        edge = edge if edge in EDGE_ORDER else "left"
        off = max(0, min(8000, int(off)))
        length = max(40, min(3000, int(length)))
        self._pending_desktop = (edge, off, length)
        self._desktop_edge = edge
        self._update_detail_live()

    def _on_desktop_thick(self, thick):
        if self._loading:
            return
        self._pending_thick = max(4, min(40, int(thick)))
        self._update_detail_live()

    def _on_desktop_edge(self, edge):
        if self._loading:
            return
        self._desktop_edge = edge if edge in EDGE_ORDER else "left"
        self._update_detail_live()

    def _apply_desktop(self, commit_edge=False):
        if self._loading or self._applying_desktop:
            return
        proc = (self._app or "").lower()
        if not proc:
            return
        pd = self._pending_desktop
        pt = self._pending_thick
        edge = self._desktop_edge
        need_edge = bool(
            commit_edge and edge in EDGE_ORDER and edge != self._app_edge(proc)
        )
        if not pd and pt is None and not need_edge:
            return
        self._pending_desktop = None
        self._pending_thick = None
        was = self._loading
        self._loading = True
        self._applying_desktop = True
        try:
            if pd:
                edge_pd, off, length = pd
                self.win.set_app_edge_pos(
                    proc, edge_pd, align="custom", offset=int(off), length=int(length),
                    extra={"strip_length_mode": "custom"},
                )
            if pt is not None:
                self.win.set_app_style(proc, {"visible_pixels": int(pt)})
            if need_edge:
                # the edge picked in the desktop overlay becomes this app's dock
                # edge: update the "贴边应用" row and really move its docked
                # windows to the new edge (also when the app was docked via hotkey
                # and is not in the auto-dock list)
                try:
                    self.win.set_auto_dock_edge(proc, edge)
                except Exception:
                    pass
                try:
                    self.win.move_docked_process(proc, edge)
                except Exception:
                    pass
        finally:
            self._loading = was
            self._applying_desktop = False

    def _on_desktop_finished(self):
        self._desktop_timer.stop()
        # right-click / Esc / Alt+F4: always commit the pending changes
        self._apply_desktop(commit_edge=True)
        self._desktop_editor = None
        try:
            self.win.refresh_pages()
        except Exception:
            pass

    def reload(self):
        d = self.win.cfg["dock"]
        self._loading = True
        self.sw_fs.setChecked(bool(d.get("fullscreen_guard", True)))
        for edge, cb in self.cb_edges.items():
            cb.setChecked(bool(d.get("edges", {}).get(edge, True)))
        self.sw_drag.setChecked(bool(d.get("auto_dock_drag", False)))
        self.sp_magnet.setValue(int(d.get("magnet_distance", 40)))
        self.sp_guard.setValue(int(d.get("snap_guard", 6)))
        self.sp_edge_pct.setValue(int(d.get("edge_switch_pct", 12)))
        self.sp_zone.setValue(int(d.get("reveal_zone", 15)))
        self.sp_delay.setValue(int(d.get("hide_delay_ms", 280)))
        self.sp_anim.setValue(int(d.get("animation_ms", 230)))
        self._refresh_curve_combo()
        self.curve_preview.set_duration(int(d.get("animation_ms", 230)))
        self.sw_keep.setChecked(bool(d.get("keep_position", True)))
        self._ensure_app()
        self._reload_app_list()
        self._reload_app_detail()
        self._loading = False


# --------------------------------------------------------------------- Hotkeys
class HotkeysPage(Page):
    def __init__(self, win):
        super().__init__(win)
        self.header(
            "快捷键",
            "点击按钮后直接按下新的组合键即可修改（Esc 取消）；点右侧 × 或按 Backspace / Delete 可清除快捷键，相当于停用该功能。修改后立即生效",
        )
        self.card = Card("全局快捷键")
        self.edits = {}
        self.status_labels = {}
        for action, title, desc in HOTKEY_META:
            edit = HotkeyEdit("", self)
            edit.hotkeyChanged.connect(lambda text, a=action: self._on_edit(a, text))
            status = CaptionLabel("", self)
            status.setFixedWidth(64)
            status.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            clear_btn = TransparentToolButton(FIF.CLOSE, self)
            clear_btn.setToolTip("清除快捷键（停用该功能）")
            clear_btn.clicked.connect(lambda checked=False, a=action: self._clear(a))
            self.edits[action] = edit
            self.status_labels[action] = status
            self.card.add(Row(title, desc, [status, edit, clear_btn]))
        self.vbox.addWidget(self.card)

        self.card_reset = Card("恢复默认")
        row = QHBoxLayout()
        row.setSpacing(10)
        b = PushButton("恢复默认快捷键", self)
        b.setIcon(FIF.SYNC)
        b.clicked.connect(self.win.reset_hotkeys)
        row.addWidget(b)
        row.addStretch(1)
        self.card_reset.add_layout(row)
        self.vbox.addWidget(self.card_reset)

    def _on_edit(self, action, text):
        if self._loading:
            return
        self.win.update_hotkey(action, text)

    def _clear(self, action):
        edit = self.edits.get(action)
        if edit is not None:
            edit.set_hotkey("")
        self.win.update_hotkey(action, "")

    def set_status(self, status):
        for action, lbl in self.status_labels.items():
            st = status.get(action)
            if st is True:
                lbl.setText("已生效")
                lbl.setStyleSheet("color: #22c55e;")
            elif st is False:
                lbl.setText("被占用")
                lbl.setStyleSheet("color: #ef4444;")
            else:
                lbl.setText("未设置")
                lbl.setStyleSheet("color: rgba(128, 128, 128, 0.95);")

    def reload(self):
        hk = self.win.cfg.get("hotkeys", {})
        self._loading = True
        for action, edit in self.edits.items():
            edit.set_hotkey(hk.get(action, ""))
        self._loading = False


# --------------------------------------------------------------------- Pin
class PinPage(Page):
    def __init__(self, win):
        super().__init__(win)
        self.header("置顶", "把某个窗口固定在所有窗口最前面：可以临时置顶当前窗口，也可以把应用加入「自动置顶」名单")

        self.card_how = Card("置顶当前窗口")
        self.lbl_hotkey = BodyLabel("", self)
        self.card_how.add(Row("快捷键", None, self.lbl_hotkey))
        row = QHBoxLayout()
        row.setSpacing(10)
        b = PushButton("置顶 / 取消置顶最近使用的窗口", self)
        b.clicked.connect(lambda: self.win.native.toggle_pin_fg())
        row.addWidget(b)
        row.addStretch(1)
        self.card_how.add_layout(row)
        self.vbox.addWidget(self.card_how)

        self.card_pinned = Card("已置顶的窗口", "当前处于「始终置顶」状态的窗口")
        self.pin_layout = QVBoxLayout()
        self.pin_layout.setSpacing(6)
        self.card_pinned.add_layout(self.pin_layout)
        self.vbox.addWidget(self.card_pinned)

        self.card_auto = Card("自动置顶的应用", "名单里的应用每次打开都会自动置顶；按快捷键取消置顶后，下次重新聚焦还会置顶")
        self.auto_layout = QVBoxLayout()
        self.auto_layout.setSpacing(6)
        self.card_auto.add_layout(self.auto_layout)
        row2 = QHBoxLayout()
        row2.setSpacing(10)
        b2 = PushButton("从运行中的应用选择…", self)
        b2.setIcon(FIF.SEARCH)
        b2.clicked.connect(self._pick)
        row2.addWidget(b2)
        row2.addStretch(1)
        self.card_auto.add_layout(row2)
        self.vbox.addWidget(self.card_auto)

    def _pick(self):
        apps = running_apps()
        if not apps:
            self.win.toast("提示", "没有找到正在运行的应用窗口")
            return
        dlg = AppPickerDialog(apps, self.win, title="添加到自动置顶名单")
        if dlg.exec():
            a = dlg.selected()
            if a:
                if self.win.add_auto_pin(a["process"], a["name"]):
                    self.win.toast("已添加", "%s 已加入自动置顶名单" % a["process"])
                else:
                    self.win.toast("提示", "%s 已在自动置顶名单中" % a["process"])

    def set_pinned(self, items):
        clear_layout(self.pin_layout)
        if not items:
            self.pin_layout.addWidget(mute_label(CaptionLabel("暂无已置顶的窗口", self)))
            return
        for it in items:
            sub = "%s  ·  %s" % (it.get("process", ""), "自动置顶" if it.get("auto") else "手动置顶")
            t = TransparentToolButton(FIF.UNPIN, self)
            t.setToolTip("取消置顶")
            t.clicked.connect(lambda checked=False, h=it["hwnd"]: self.win.native.unpin_window(h))
            self.pin_layout.addWidget(AppRow(icon_for_exe(it.get("exe")), it.get("title", ""), sub, [t], self))

    def reload(self):
        cfg = self.win.cfg
        self.lbl_hotkey.setText(pretty_hotkey(cfg.get("hotkeys", {}).get("pin_toggle", "")) or "未设置")
        clear_layout(self.auto_layout)
        entries = cfg.get("auto_pin", [])
        if not entries:
            self.auto_layout.addWidget(mute_label(CaptionLabel("暂无自动置顶的应用", self)))
            return
        exe_map = {a["process"].lower(): a["exe"] for a in running_apps()}
        for e in entries:
            proc = e.get("process", "")
            t = TransparentToolButton(FIF.DELETE, self)
            t.setToolTip("移出自动置顶名单")
            t.clicked.connect(lambda checked=False, p=proc: self.win.remove_auto_pin(p))
            self.auto_layout.addWidget(
                AppRow(icon_for_exe(exe_map.get(proc.lower(), "")), os.path.splitext(proc)[0], proc + "  ·  自动置顶", [t], self)
            )


# --------------------------------------------------------------------- Settings
class SettingsPage(Page):
    def __init__(self, win):
        super().__init__(win)
        self.header("设置", "启动与程序信息")

        self.card_start = Card("启动")
        self.sw_auto = SwitchButton(self)
        self.sw_auto.setOnText("开启")
        self.sw_auto.setOffText("关闭")
        self.sw_auto.checkedChanged.connect(self._on_autostart)
        self.card_start.add(
            Row("开机自启动", "登录 Windows 后静默启动到系统托盘，不弹出主界面", self.sw_auto)
        )
        self.sw_onboard = SwitchButton(self)
        self.sw_onboard.setOnText("开启")
        self.sw_onboard.setOffText("关闭")
        self.sw_onboard.checkedChanged.connect(self._on_onboard_switch)
        self.card_start.add(
            Row("启动时显示新手引导", "首次使用或开启时，启动后弹出功能简介（可在引导里勾选「不再提醒」）", self.sw_onboard)
        )
        row_ob = QHBoxLayout()
        row_ob.setSpacing(10)
        b_ob = PushButton("查看新手引导", self)
        b_ob.setIcon(FIF.HELP)
        b_ob.clicked.connect(self.win.show_onboarding)
        row_ob.addWidget(b_ob)
        row_ob.addStretch(1)
        self.card_start.add_layout(row_ob)
        self.vbox.addWidget(self.card_start)

        self.card_info = Card("程序信息")
        self.lbl_version = BodyLabel("MarginTab " + APP_VERSION, self)
        self.card_info.add(Row("当前版本", "正在运行的 MarginTab 版本号", self.lbl_version))
        self.card_info.add(mute_label(CaptionLabel("配置文件", self)))
        self.lbl_path = mute_label(CaptionLabel(C.config_path(), self))
        self.lbl_path.setWordWrap(True)
        self.lbl_path.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.card_info.add(self.lbl_path)
        row = QHBoxLayout()
        row.setSpacing(10)
        b = PushButton("打开配置文件夹", self)
        b.setIcon(FIF.FOLDER)
        b.clicked.connect(lambda: os.startfile(C.app_dir()))
        row.addWidget(b)
        row.addStretch(1)
        self.card_info.add_layout(row)
        self.vbox.addWidget(self.card_info)

        self.card_update = Card("更新")
        self.sw_upd = SwitchButton(self)
        self.sw_upd.setOnText("开启")
        self.sw_upd.setOffText("关闭")
        self.sw_upd.checkedChanged.connect(self._on_autoupdate)
        self.card_update.add(
            Row("启动时自动检查更新", "启动后在后台检查 GitHub 上是否有新版本，有新版本时提示", self.sw_upd)
        )
        self.lbl_update = mute_label(CaptionLabel("", self))
        self.btn_update = PushButton("检查更新", self)
        self.btn_update.setIcon(FIF.SYNC)
        self.btn_update.clicked.connect(lambda: self.win.check_updates(True))
        self.card_update.add(
            Row(
                "检查新版本",
                "发现新版本时可直接在软件内下载并安装（配置与设置会保留）；安装失败时会打开 GitHub 下载页",
                [self.lbl_update, self.btn_update],
            )
        )
        self.vbox.addWidget(self.card_update)

        self.card_credit = Card("开源与致谢")
        self.card_credit.add(
            HyperlinkCard(
                "https://github.com/VeiQiuLab/EdgeFlow",
                "打开",
                FIF.LINK,
                "EdgeFlow（设计参考 · MIT License）",
                "贴边停靠 / 自动隐藏 / 拖拽停靠的思路与部分默认参数参考自 VeiQiuLab/EdgeFlow，特此致谢",
                self,
            )
        )
        self.card_credit.add(
            HyperlinkCard(
                "https://github.com/zhiyiYo/PyQt-Fluent-Widgets",
                "打开",
                FIF.LINK,
                "PySide6-Fluent-Widgets（界面组件 · GPLv3）",
                "zhiyiYo/PyQt-Fluent-Widgets — 界面控件库",
                self,
            )
        )
        self.card_credit.add(
            HyperlinkCard(
                "https://www.qt.io/qt-for-python",
                "打开",
                FIF.LINK,
                "PySide6 / Qt for Python（LGPLv3）",
                "Qt 官方 Python 绑定，界面运行环境",
                self,
            )
        )
        self.card_credit.add(
            HyperlinkCard(
                "https://pyinstaller.org",
                "打开",
                FIF.LINK,
                "PyInstaller（打包工具 · GPLv2 含打包例外）",
                "把程序打包成免安装的 exe",
                self,
            )
        )
        note = mute_label(CaptionLabel("完整许可证与版权声明见程序目录下的 THIRD_PARTY_NOTICES.txt（开源声明.txt）", self))
        note.setWordWrap(True)
        self.card_credit.add(note)
        self.vbox.addWidget(self.card_credit)

        self.card_quit = Card("退出")
        row2 = QHBoxLayout()
        row2.setSpacing(10)
        bq = PushButton("退出 MarginTab", self)
        bq.setIcon(FIF.POWER_BUTTON)
        bq.clicked.connect(self.win.quit_app)
        row2.addWidget(bq)
        row2.addStretch(1)
        self.card_quit.add_layout(row2)
        self.vbox.addWidget(self.card_quit)

    def _on_autostart(self, checked):
        if self._loading:
            return
        set_autostart(bool(checked))
        cfg = self.win.native.get_config()
        cfg["autostart"] = bool(checked)
        self.win._apply(cfg)

    def _on_onboard_switch(self, checked):
        if self._loading:
            return
        self.win.set_show_onboarding(bool(checked))

    def _on_autoupdate(self, checked):
        if self._loading:
            return
        self.win.set_check_updates(bool(checked))

    def set_update_status(self, text):
        try:
            self.lbl_update.setText(text or "")
        except Exception:
            pass

    def reload(self):
        self._loading = True
        self.sw_auto.setChecked(bool(self.win.cfg.get("autostart", False)))
        self.sw_onboard.setChecked(bool(self.win.cfg.get("show_onboarding", True)))
        self.sw_upd.setChecked(bool(self.win.cfg.get("check_updates", True)))
        self._loading = False


def set_autostart(enable):
    import winreg

    try:
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run",
            0, winreg.KEY_SET_VALUE,
        )
    except OSError:
        return
    try:
        if enable:
            if getattr(sys, "frozen", False):
                cmd = '"%s" --autostart' % sys.executable
            else:
                pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
                exe = pyw if os.path.isfile(pyw) else sys.executable
                cmd = '"%s" "%s" --autostart' % (exe, os.path.join(C.app_dir(), "margintab.py"))
            winreg.SetValueEx(key, "MarginTab", 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(key, "MarginTab")
            except FileNotFoundError:
                pass
    except OSError:
        pass
    finally:
        winreg.CloseKey(key)
