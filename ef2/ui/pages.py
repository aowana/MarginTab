"""Settings pages for MarginTab."""

import os
import sys

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout
from qfluentwidgets import (
    ScrollArea, TitleLabel, BodyLabel, CaptionLabel, SwitchButton,
    CheckBox, SpinBox, PushButton, TransparentToolButton,
    HyperlinkCard, ComboBox, ColorPickerButton, FluentIcon as FIF,
)

from .. import __version__ as APP_VERSION
from .. import config as C
from ..apps import running_apps
from ..easing import REVEAL_CURVES, REVEAL_CURVE_IDS
from .widgets import (
    Card, Row, HotkeyEdit, AppRow, AppPickerDialog, clear_layout,
    icon_for_exe, pretty_hotkey, mute_label, CurvePreview, CurveDialog,
)

EDGE_LABELS = {"left": "左侧", "right": "右侧", "top": "顶部", "bottom": "底部"}
EDGE_ORDER = ["left", "right", "top", "bottom"]
LEN_MODE_KEYS = ["custom", "full", "window", "none"]
LEN_MODE_LABELS = ["自定义", "满屏", "窗口高度", "隐藏"]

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
        self.header("贴边隐藏", "设置停靠边缘、细条颜色 / 不透明度 / 长度与鼠标唤出热区；修改后立即生效")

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

        # -- strip appearance
        self.card_strip = Card("边缘细条", "窗口收起后贴在屏幕边缘的细条外观：颜色、不透明度、长度和厚度")
        self.btn_color = ColorPickerButton(QColor("#29F1FF"), "细条颜色", self)
        self.btn_color.colorChanged.connect(self._on_color)
        self.card_strip.add(Row("细条颜色", "点击色块选择任意颜色", self.btn_color))
        self.sp_opacity = self._spin(10, 100, "%", 150)
        self.sp_opacity.valueChanged.connect(lambda v: self._set("strip_opacity", int(v)))
        self.card_strip.add(Row("细条不透明度", "100% 为完全不透明，数值越低越通透", self.sp_opacity))
        self.cb_len_mode = ComboBox(self)
        self.cb_len_mode.addItems(LEN_MODE_LABELS)
        self.cb_len_mode.setFixedWidth(150)
        self.cb_len_mode.activated.connect(self._on_len_mode)
        self.card_strip.add(
            Row("细条长度模式", "满屏 = 铺满整条屏幕边；窗口高度 = 与窗口贴边一边等长；隐藏 = 不显示细条", self.cb_len_mode)
        )
        self.sp_length = self._spin(40, 3000, "px", 170, step=10)
        self.sp_length.valueChanged.connect(lambda v: self._set("strip_length", int(v)))
        self.card_strip.add(
            Row("自定义细条长度", "仅模式为「自定义」时生效；左右贴边时是高度，上下贴边时是长度", self.sp_length)
        )
        self.sp_vis = self._spin(4, 40, "px", 170)
        self.sp_vis.valueChanged.connect(lambda v: self._set("visible_pixels", int(v)))
        self.card_strip.add(Row("细条厚度", "细条贴在屏幕边缘的宽度，数值越大越显眼", self.sp_vis))
        self.vbox.addWidget(self.card_strip)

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
                "收起后再展开时窗口回到停靠前的位置，不会跳到屏幕边缘；屏幕边缘到窗口之间（窗口上下范围内）的空隙也算窗口的一部分，鼠标在里面不会收起（适合超宽屏）",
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
            Row("磁吸距离", "松手时窗口边缘（或鼠标）离屏幕边小于这个距离就会停靠，不含最外侧的系统分屏保留区；输入完成后会在屏幕上预览实际范围", [self.sp_magnet, self.btn_magnet_preview])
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

        # -- auto dock apps
        self.card_auto = Card(
            "自动贴边的应用",
            "名单里的应用每次打开（或重新切到前台）都会自动停靠到指定边缘；可在右侧选择停靠到 左 / 右 / 上 / 下，点 × 移出名单",
        )
        self.auto_layout = QVBoxLayout()
        self.auto_layout.setSpacing(6)
        self.card_auto.add_layout(self.auto_layout)
        row_auto = QHBoxLayout()
        row_auto.setSpacing(10)
        b_auto = PushButton("从运行中的应用选择…", self)
        b_auto.setIcon(FIF.SEARCH)
        b_auto.clicked.connect(self._pick_auto)
        row_auto.addWidget(b_auto)
        row_auto.addStretch(1)
        self.card_auto.add_layout(row_auto)
        self.vbox.addWidget(self.card_auto)

        # -- docked windows
        self.card_docked = Card("已停靠的窗口", "当前被贴边管理的窗口；可在这里更改停靠位置（左 / 右 / 上 / 下），点「×」取消停靠。已停靠的窗口直接拖标题栏或边框调整位置、大小，停靠状态保持不变")
        self.dock_list = QVBoxLayout()
        self.dock_list.setSpacing(6)
        self.card_docked.add_layout(self.dock_list)
        self.vbox.addWidget(self.card_docked)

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

    def _on_color(self, color):
        if self._loading:
            return
        self.win.update_dock("strip_color", QColor(color).name().upper())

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

    def _on_len_mode(self, idx):
        if self._loading:
            return
        mode = LEN_MODE_KEYS[idx] if 0 <= idx < len(LEN_MODE_KEYS) else "custom"
        self.sp_length.setEnabled(mode == "custom")
        self.win.update_dock("strip_length_mode", mode)

    def _pick_auto(self):
        apps = running_apps()
        if not apps:
            self.win.toast("提示", "没有找到正在运行的应用窗口")
            return
        dlg = AppPickerDialog(apps, self.win, title="添加到自动贴边名单")
        if dlg.exec():
            a = dlg.selected()
            if a:
                if self.win.add_auto_dock(a["process"], a["name"], a.get("exe", "")):
                    self.win.toast("已添加", "%s 已加入自动贴边名单" % a["process"])
                else:
                    self.win.toast("提示", "%s 已在自动贴边名单中" % a["process"])

    def _reload_auto_list(self):
        clear_layout(self.auto_layout)
        entries = self.win.cfg.get("auto_dock", [])
        if not entries:
            self.auto_layout.addWidget(mute_label(CaptionLabel("暂无自动贴边的应用", self)))
            return
        exe_map = {a["process"].lower(): a["exe"] for a in running_apps()}
        for e in entries:
            proc = e.get("process", "")
            edge = e.get("edge", "left")
            cb = ComboBox(self)
            cb.addItems(["左侧", "右侧", "顶部", "底部"])
            cb.setCurrentIndex(EDGE_ORDER.index(edge) if edge in EDGE_ORDER else 0)
            cb.setFixedWidth(96)
            cb.activated.connect(lambda idx, p=proc: self.win.set_auto_dock_edge(p, EDGE_ORDER[idx]))
            t = TransparentToolButton(FIF.DELETE, self)
            t.setToolTip("移出自动贴边名单")
            t.clicked.connect(lambda checked=False, p=proc: self.win.remove_auto_dock(p))
            exe = exe_map.get(proc.lower()) or e.get("exe", "")
            self.auto_layout.addWidget(
                AppRow(icon_for_exe(exe), os.path.splitext(proc)[0], proc + "  ·  自动贴边", [cb, t], self)
            )

    def set_docked(self, items):
        clear_layout(self.dock_list)
        if not items:
            self.dock_list.addWidget(mute_label(CaptionLabel("暂无已停靠的窗口", self)))
            return
        for it in items:
            state_txt = "已收起" if it.get("state") == "hidden" else "已停靠"
            sub = "%s  ·  %s" % (it.get("process", ""), state_txt)
            btns = []
            cb = ComboBox(self)
            cb.addItems(["左侧", "右侧", "顶部", "底部"])
            edge = it.get("edge", "left")
            cb.setCurrentIndex(EDGE_ORDER.index(edge) if edge in EDGE_ORDER else 0)
            cb.setFixedWidth(96)
            cb.activated.connect(
                lambda idx, h=it["hwnd"]: self.win.native.move_window(h, EDGE_ORDER[idx])
            )
            btns.append(cb)
            if it.get("state") == "hidden":
                b = PushButton("展开", self)
                b.setFixedWidth(72)
                b.clicked.connect(lambda checked=False, h=it["hwnd"]: self.win.native.show_window(h))
                btns.append(b)
            t = TransparentToolButton(FIF.CLOSE, self)
            t.setToolTip("取消停靠（还原到停靠前的位置和大小）")
            t.clicked.connect(lambda checked=False, h=it["hwnd"]: self.win.native.undock_window(h))
            btns.append(t)
            self.dock_list.addWidget(AppRow(icon_for_exe(it.get("exe")), it.get("title", ""), sub, btns, self))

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
        self.sp_vis.setValue(int(d.get("visible_pixels", 8)))
        self.sp_opacity.setValue(int(d.get("strip_opacity", 95)))
        self.sp_length.setValue(int(d.get("strip_length", 200)))
        mode = d.get("strip_length_mode", "custom")
        self.cb_len_mode.setCurrentIndex(LEN_MODE_KEYS.index(mode) if mode in LEN_MODE_KEYS else 0)
        self.sp_length.setEnabled(mode == "custom")
        self.btn_color.setColor(QColor(d.get("strip_color", "#29F1FF")))
        self.sp_zone.setValue(int(d.get("reveal_zone", 15)))
        self.sp_delay.setValue(int(d.get("hide_delay_ms", 280)))
        self.sp_anim.setValue(int(d.get("animation_ms", 230)))
        self._refresh_curve_combo()
        self.curve_preview.set_duration(int(d.get("animation_ms", 230)))
        self.sw_keep.setChecked(bool(d.get("keep_position", True)))
        self._reload_auto_list()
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

    def reload(self):
        self._loading = True
        self.sw_auto.setChecked(bool(self.win.cfg.get("autostart", False)))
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
