# MarginTab

把任意窗口「收」进屏幕边缘的 Windows 桌面效率工具：**全局快捷键停靠 → 自动滑出只剩一条细条 → 鼠标碰到细条或屏幕边缘即滑出 → 移开自动收回**，并支持一键置顶、拖拽停靠、AE 风格的弹出曲线与自定义细条外观。

名字取意「贴在页边的标签」（MarginTab = Margin + Tab）：收起后留在屏幕边缘的是一条可唤出的细条，而不是一个图标。

> 当前版本：**3.2**　|　平台：Windows 10 / 11　|　协议：[GPL-3.0](LICENSE)

---

## 功能特性

### 停靠与隐藏

- **快捷键停靠 / 取消停靠**：`Ctrl+Alt+←/→/↑/↓` 把当前窗口停靠到左 / 右 / 上 / 下；对同一个窗口再按一次相同方向即取消停靠并还原；按另一个方向直接换边停靠。
- **自动收起**：鼠标移出窗口后延迟片刻（默认 280ms）窗口自动滑回屏幕边缘外，只留一条细条；窗口在前台、正在点击或打字时也会收起（并把焦点交还给前一个窗口）。
- **鼠标唤出**：鼠标移到细条或屏幕边缘热区即滑出并置于最上层；全屏应用时可暂停唤出（最大化窗口不算全屏）。
- **细条外观**：颜色、不透明度、厚度、长度均可调（长度支持「自定义 / 满屏 / 窗口高度 / 隐藏」）。
- **显示桌面兼容**：点任务栏「显示桌面」后细条仍在，鼠标移到边缘即可唤出。

### 3.x 新增的停靠体验

- **红框区域保持展开**：窗口停靠在左边时，屏幕左边缘到窗口左侧之间、窗口上下范围内的那一块空隙也算窗口的一部分，鼠标在里面不会收起；窗口上方 / 下方的同列区域不算。
- **展开时回到停靠前的位置**：停靠后展开不会跳到屏幕边缘，而是滑回停靠前的位置（适合超宽屏）；可在设置里关闭恢复贴边模式。
- **拖拽调整不取消停靠**：拖动已停靠窗口的标题栏或边框调整位置 / 大小后仍保持停靠，展开位置、滑出方向、隐藏位置和细条长度随新位置 / 新大小更新；拖到屏幕另一半时停靠边会自动换到靠窗口更近的一侧（换边阈值可在设置里填写，默认 12%，缩放窗口始终不换边）。拖到最外侧系统分屏保留区松手或拖成最大化时才交还给 Windows。
- **与 Windows 分屏共存**：拖拽停靠时最外侧 6px 交给系统分屏，往里才是 MarginTab 的磁吸停靠区（两个距离均可调）；修改磁吸距离时会在屏幕上预览实际范围。
- **弹出曲线（类似 AE 图表编辑器）**：内置 9 条曲线 —— 平滑缓出、强力弹出（Expo）、迅捷落地（Quint）、圆弧弹出（Circ）、缓入缓出（Easy Ease）、线性、回弹（Back）、弹簧（Elastic）、弹跳（Bounce）；也可点「自定义…」拖动两个控制点定义 cubic-bezier 曲线（纵向可超过 1 做回弹），支持新建多条、复制、改名、删除。选中后设置页实时绘制曲线并循环演示窗口弹出效果。

### 其他

- **一键置顶**：`Ctrl+Alt+T` 切换当前窗口置顶，屏幕中间显示状态提示；支持「自动置顶」应用名单。
- **自动贴边的应用**：从运行中的应用里选择名单并指定停靠边缘，名单内的应用每次打开或切到前台都会自动贴边。
- **已停靠窗口管理**：在「贴边隐藏」页查看已停靠窗口、更改停靠位置、展开或取消停靠。
- **快捷键全部可自定义**：点按钮后直接按新组合键，可清除、可一键恢复默认。
- **静默开机自启**：登录后只启动到系统托盘，不弹主界面。
- **界面**：基于 [PySide6-Fluent-Widgets](https://github.com/zhiyiYo/PyQt-Fluent-Widgets) 的 Fluent Design 风格，支持浅色 / 深色 / 跟随系统，导航栏可收起。

---

## 默认快捷键

| 功能 | 默认快捷键 |
|---|---|
| 停靠到屏幕左侧 / 再按取消 | `Ctrl+Alt+Left` |
| 停靠到屏幕右侧 / 再按取消 | `Ctrl+Alt+Right` |
| 停靠到屏幕顶部 / 再按取消 | `Ctrl+Alt+Up` |
| 停靠到屏幕底部 / 再按取消 | `Ctrl+Alt+Down` |
| 取消停靠（还原位置和大小） | `Ctrl+Alt+D` |
| 置顶 / 取消置顶当前窗口 | `Ctrl+Alt+T` |
| 显示所有收起的窗口 | `Ctrl+Alt+S` |

---

## 下载与运行

- **普通用户**：下载 Releases 中的 `侧签MarginTab-x.y-便携版.zip`，解压后运行 `侧签MarginTab.exe`（免安装，配置保存在同目录的 `config.json`）。
- **从源码运行**：

  ```bash
  pip install -r requirements.txt
  python margintab.py
  ```

  需要 Windows 10 / 11 与 Python 3.10+（开发环境为 Python 3.13）。

---

## 从源码打包

```bash
pip install -r requirements.txt pyinstaller
python -m PyInstaller MarginTab.spec --noconfirm
```

产物在 `dist/侧签MarginTab/侧签MarginTab.exe`。

---

## 目录结构

```
margintab.py              入口（支持 --autostart 静默启动到托盘）
ef2/
  winapi.py             Win32 ctypes 封装（热键、WinEvent 钩子、边缘细条浮层窗口、DWM 可见边框等）
  native.py             后台线程：隐藏消息窗口、全局热键、WinEvent 钩子、停靠 / 隐藏状态机、细条浮层、拖拽停靠、置顶、HUD
  config.py             JSON 配置（含默认值清洗与校验）
  easing.py             弹出曲线：9 条内置曲线 + 用户自定义 cubic-bezier
  hotkeys.py            快捷键字符串 <-> 修饰键 / 虚拟键
  apps.py               枚举运行中的应用
  bridge.py             Qt 信号桥
  ui/
    widgets.py          Card / Row / HotkeyEdit / 曲线预览与自定义曲线编辑器 / HUD / 图标
    pages.py            贴边隐藏 / 置顶 / 快捷键 / 设置
    main_window.py      FluentWindow + 托盘
assets/icon.ico         应用图标
MarginTab.spec            PyInstaller 打包配置
THIRD_PARTY_NOTICES.txt 第三方组件与许可声明
LICENSE                 GPL-3.0 许可证
```

---

## 配置说明（`config.json`）

首次运行会在程序同目录生成 `config.json`，设置页的所有修改都会即时写入。常用字段：

| 字段 | 说明 | 默认值 |
|---|---|---|
| `dock.edges` | 启用停靠的边缘（left / right / top / bottom） | 全部启用 |
| `dock.auto_dock_drag` | 拖拽窗口到屏幕边缘时自动停靠 | `true` |
| `dock.magnet_distance` | 拖拽停靠的磁吸距离（px） | `60` |
| `dock.snap_guard` | 最外侧留给 Windows 分屏的保留区（px） | `6` |
| `dock.keep_position` | 展开时回到停靠前的位置；空隙（红框）算窗口一部分 | `true` |
| `dock.edge_switch_pct` | 拖动已停靠窗口时换边的阈值（屏幕宽 / 高的百分比） | `12` |
| `dock.strip_length_mode` | 细条长度模式：`custom` / `full` / `window` / `hidden` | `window` |
| `dock.reveal_zone` | 边缘唤出热区（px） | `15` |
| `dock.hide_delay_ms` | 鼠标移出后延迟收起（ms） | `280` |
| `dock.animation_ms` | 弹出 / 收回动画时长（ms） | `230` |
| `dock.reveal_curve` | 弹出曲线：内置 id（如 `smooth`、`bounce`）或 `custom:<id>` | `smooth` |
| `dock.custom_curves` | 自定义曲线列表：`{id, name, p1:[x,y], p2:[x,y]}` | `[]` |
| `hotkeys` | 各项全局快捷键 | 见上表 |
| `auto_dock` | 自动贴边应用名单 | `[]` |
| `excluded` / `kept` | 不拦截 / 强制管理的窗口类名 | `[]` |
| `autostart` | 开机自启 | `false` |

---

## 开源协议与致谢

本项目以 **GNU General Public License v3.0** 发布，详见 [LICENSE](LICENSE)。

- **EdgeFlow** — <https://github.com/VeiQiuLab/EdgeFlow>（MIT License，Copyright (c) 2026 EdgeFlow contributors）：贴边停靠 / 自动隐藏 / 拖拽停靠的整体思路、窗口黑名单、部分默认参数与日志措辞参考自该项目。MarginTab 为 Python 独立实现，未包含其源代码，并按其协议在 [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt) 中保留了版权与许可声明。
- **PySide6-Fluent-Widgets** — <https://github.com/zhiyiYo/PyQt-Fluent-Widgets>（GPLv3）：界面控件库。
- **PySide6 / Qt for Python** — <https://www.qt.io/qt-for-python>（LGPLv3）。
- **PyInstaller** — <https://pyinstaller.org>（GPLv2，含打包例外）。

完整的第三方声明见 [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt)，程序设置页的「开源与致谢」中也有入口。

---

## English

**MarginTab** is a Windows desktop utility that tucks any window into the edge of the screen: press a global hotkey to dock the active window, it slides off-screen leaving a thin colored strip, and pops back out when the mouse touches the strip or screen edge. It keeps Windows Snap intact (the outermost pixels are reserved for Aero Snap), lets you drag or resize docked windows without losing the dock, and ships with AE-style reveal curves (Cubic / Expo / Quint / Circ / Easy Ease / Linear / Back / Elastic / Bounce) plus user-defined cubic-bezier curves. Built with Python, PySide6 and PySide6-Fluent-Widgets.

Licensed under GPL-3.0. Special thanks to [EdgeFlow](https://github.com/VeiQiuLab/EdgeFlow) (MIT) for the design inspiration.
