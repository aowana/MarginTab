# MarginTab

把任意窗口「收」进屏幕边缘的 Windows 桌面效率工具：**全局快捷键停靠 → 自动滑出只剩一条细条 → 鼠标碰到细条或屏幕边缘即滑出 → 移开自动收回**，并支持一键置顶、拖拽停靠（带磁吸距离预览）、AE 风格的弹出曲线、先选择运行中的应用贴靠再按软件独立设置细条颜色 / 不透明度 / 长度 / 厚度 / 每条边的位置（可在桌面上直接拖动调整）、可把贴靠的软件从任务栏隐藏、新手引导与在线更新（更新后自动恢复已停靠的窗口）。

> 当前版本：**4.2**　|　平台：Windows 10 / 11　|　协议：[GPL-3.0](LICENSE)

---

## 功能特性

### 停靠与隐藏

- **快捷键停靠 / 取消停靠**：`Ctrl+Alt+←/→/↑/↓` 把当前窗口停靠到左 / 右 / 上 / 下；对同一个窗口再按一次相同方向即取消停靠并还原；按另一个方向直接换边停靠。
- **自动收起**：鼠标移出窗口后延迟片刻（默认 280ms）窗口自动滑回屏幕边缘外，只留一条细条；窗口在前台、正在点击或打字时也会收起（并把焦点交还给前一个窗口）。
- **鼠标唤出**：鼠标移到细条或屏幕边缘热区即滑出并置于最上层；全屏应用时可暂停唤出（最大化窗口不算全屏）。
- **细条外观**：颜色、不透明度、厚度、长度均可调（长度支持「自定义 / 满屏 / 窗口高度 / 隐藏」）；位置可自由拖动摆放（见 3.4 新增）。
- **显示桌面兼容**：点任务栏「显示桌面」后细条仍在，鼠标移到边缘即可唤出。

### 3.x 新增的停靠体验

- **只把窗口本身算作展开区域**：窗口展开后，鼠标只要移出窗口（即使还停在屏幕边缘到窗口之间的空隙里）就会自动收回；空隙只在窗口从细条弹出、鼠标还没碰到窗口时作为「走到窗口」的通道，不会一直把窗口撑开。
- **展开时回到停靠前的位置**：停靠后展开不会跳到屏幕边缘，而是滑回停靠前的位置（适合超宽屏）；可在设置里关闭恢复贴边模式。
- **拖拽调整不取消停靠**：拖动已停靠窗口的标题栏或边框调整位置 / 大小后仍保持停靠，展开位置、滑出方向、隐藏位置和细条长度随新位置 / 新大小更新；拖到屏幕另一半时停靠边会自动换到靠窗口更近的一侧（换边阈值可在设置里填写，默认 12%，缩放窗口始终不换边）。拖到最外侧系统分屏保留区松手或拖成最大化时才交还给 Windows。
- **与 Windows 分屏共存**：拖拽停靠时最外侧 6px 交给系统分屏，往里才是 MarginTab 的磁吸停靠区（两个距离均可调）；修改磁吸距离时会在屏幕上预览实际范围。
- **弹出曲线**：内置 9 条曲线 —— 平滑缓出、强力弹出（Expo）、迅捷落地（Quint）、圆弧弹出（Circ）、缓入缓出（Easy Ease）、线性、回弹（Back）、弹簧（Elastic）、弹跳（Bounce）；也可点「自定义…」拖动两个控制点定义 cubic-bezier 曲线（纵向可超过 1 做回弹），支持新建多条、复制、改名、删除。选中后设置页实时绘制曲线并循环演示窗口弹出效果。

### 4.2 新增

- **修复「置顶」页卡片中间大片空白**：页面内容比窗口矮时，卡片会被拉伸到整个页面高度、行内的弹簧把快捷键和按钮撑开；现在卡片和设置行都按内容自然高度显示，不再出现中间空一大块。
- **「磁吸距离」右侧两个控件互换位置**：「预览」按钮移到左边、「63 px」数值框移到最右，和其他设置行的数值框右对齐。

### 4.1 新增

- **最小化 / 关闭别的软件不再让贴靠的软件冒出来**：Windows 在最小化或关闭当前前台窗口时，常会把前台顺手交给 z 序里的下一个窗口（往往就是已收起的贴靠窗口）。现在这种情况不再把它弹出来，而是把焦点交还给其他正常窗口；只有用户主动切换（点任务栏按钮 / 任务栏缩略图 / Alt+Tab）才会展开。
- **点任务栏上已贴靠的软件会弹出并置前**：点击任务栏按钮（或缩略图、Alt+Tab 切到）已收起的贴靠软件时，窗口会像点细条一样滑出并成为前台窗口；展开后会一直保持，直到鼠标移到窗口上再移开、或切换到其他窗口才收回，不会再刚弹出就被立刻收回。
- **斜向弹出路径改为「细条 → 窗口中心」**：窗口隐藏时完全在屏幕外，位置落在「细条中心 → 窗口中心」这条连线向屏外的延长线上；弹出时窗口从细条正后方沿这条线斜着射向窗口中心（比 4.0 更斜、方向直指窗口中间），收回沿原路返回。细条跟随窗口（与窗口对齐）时仍近似垂直滑出；拖动细条或拖动已停靠窗口调整位置 / 大小后都会重新计算。

### 4.0 新增

- **斜向弹出 / 收回**：窗口不再只能垂直于停靠边滑出——隐藏位置以细条为锚点计算：窗口离屏时，离停靠边最远的那条边（两个最远的角）正好落在细条两端的位置上（居中对齐细条），弹出时窗口从细条两端斜向滑到停靠位置，收回时沿原路斜向滑回。例如细条在左上角、窗口展开在屏幕中间时，窗口会从左上角斜着滑出来；细条跟随窗口（与窗口对齐）时仍然垂直滑出，不影响原有手感；拖动细条或拖动已停靠窗口调整位置 / 大小后都会重新计算斜向路径。

### 3.9 新增

- **桌面调整一定生效**：修复在桌面覆盖层切到顶部 / 右侧 / 底部并右键或 Esc 完成后，贴边应用列表的停靠边虽然变了、窗口却没有真正贴靠到新边的问题——现在完成后会同步停靠边并立即把已停靠窗口（包括已最小化或已收起在屏幕外的窗口）移到新边缘；只切换边缘、不拖动也会提交。
- **右键 / Esc 立即保存位置、长度、厚度**：覆盖层完成时不再等防抖计时器，位置 / 长度 / 厚度 / 停靠边都会同步写入 `config.json` 并生效；由代码关闭覆盖层（例如再次点「在桌面上调整…」）时也会先提交未保存的改动。
- **在下方任务栏隐藏该软件修复**：开启开关后，即使该软件的窗口当前是最小化（或已收起为细条）也会隐藏任务栏按钮，并保持最小化状态；恢复开关、移出贴边应用或退出程序时照常恢复；日志里会记录被跳过隐藏的窗口及原因，方便排查。
- **去掉「红框」概念**：鼠标移到窗口上之后再移出窗口（哪怕只是移进屏幕边缘到窗口之间的空隙）就会立刻收起，只有窗口本身算展开区域；窗口从细条弹出时，空隙只作为鼠标走到窗口的通道，离开通道又没有碰到窗口同样会收起。
- **最小化窗口不再被配置更新取消停靠**：已停靠的窗口最小化后，修改任意设置（例如切换任务栏隐藏、保存桌面调整）不会再把它从停靠状态里移除。

### 3.8 新增

- **选择运行中的应用贴靠后立即停靠**：修复了选完应用后配置被连续写入两次、导致自动停靠没有触发的问题——现在选中的应用会马上贴到屏幕边缘；已在列表里的应用再选一次也会立刻把它的窗口停靠过去（最小化的窗口会先还原再停靠）。
- **桌面调整的边会同步回贴边应用**：在桌面覆盖层里切到上 / 右 / 下边缘并完成后，贴边应用列表里的停靠边自动改成对应边缘，已停靠的窗口也会跟着移到新边；设置摘要同步显示「当前停靠边缘：顶部 / 右侧 / 底部」。
- **覆盖层操作提示居中**：在桌面上调整细条时，标题、四个边按钮和操作说明从屏幕上方移到屏幕正中间。
- **磁吸距离预览只在鼠标靠近边缘时出现**：拖动窗口时，只有鼠标进入屏幕边缘「两倍磁吸距离」范围内（例如磁吸距离 60 → 120px）才显示磁吸距离 / 系统分屏保留区预览，平时移动窗口位置不会再弹出；系统分屏保留区的大小不影响触发距离。
- **删除「已停靠的窗口」卡片**：窗口停靠位置改在桌面覆盖层里切换，取消停靠用快捷键（`Ctrl+Alt+D` 或再按一次停靠快捷键）。

### 3.7 新增

- **界面彻底中文化**：选色对话框（原 OK / Cancel / Edit Color / Red / Green / Blue / Opacity）改为「确定 / 取消 / 编辑颜色 / 红 / 绿 / 蓝 / 不透明度」，颜色按钮的悬浮提示也不再出现英文。
- **先选应用贴靠，再出专属设置**：贴边隐藏页一开始没有任何贴靠应用，也不显示详情卡片；点「选择运行中的应用贴靠…」从正在运行的应用里选一个（自动停靠到左侧），之后才出现「应用设置 · 该软件」卡片，集中设置它的细条颜色（自定义 / 跟随图标主色自动取色）、细条不透明度、长度模式和「在桌面上调整…」。上方的「贴边应用」列表可点选切换正在设置的应用、改停靠边或点「×」移出（移出时一并恢复该软件的任务栏按钮与默认设置）。
- **细条样式按软件分别保存**：颜色、不透明度、厚度、长度模式以及每条边（左 / 右 / 上 / 下）的位置和长度都只作用于当前选中的软件，保存在 `dock.app_styles["进程名.exe"]` 里；未单独设置的项继承全局默认值，互不影响。
- **在桌面上调整升级**：「在桌面上调整…」遮罩现在同时支持切边 + 拖动：顶部按钮 / Tab / 数字键 1–4 切换左、右、上、下边缘，拖动细条改位置、拖两端改长度、拖内侧把手改厚度，修改即时保存到当前软件的专属样式。设置页里重复的全局细条控件已全部移除，颜色统一归到应用详情。
- **在下方任务栏隐藏该软件**：应用设置里新增开关，开启后该软件停靠在边缘（含收起为细条）时不在任务栏显示按钮，展开、切前台或重新打开仍保持隐藏；关闭开关、把应用移出列表或退出程序时自动恢复原来的任务栏按钮。

### 3.6 新增

- **软件内更新记住已停靠窗口**：点「立即更新」前，会先记录所有已停靠窗口的位置 / 大小 / 停靠边 / 收起状态 / 细条颜色，并把它们还原到停靠前的正常位置，再下载安装新版本；新版本启动后会读取同目录的 `docked_state.json`，自动把这些窗口恢复到原来的边缘、位置、大小和收起 / 展开状态，并保留原来的细条颜色（包括按软件或图标取到的颜色）。更新后不会再出现窗口一直贴边或重启微信 / 记事本后找不到主窗口的情况。正常退出程序时也会把已停靠窗口还原到正常位置，不会把收起的窗口留在屏幕外。
- **每条边独立调整细条**：「贴边隐藏 → 调整哪条边」先选择 左侧 / 右侧 / 顶部 / 底部，再设置「自定义细条长度」「细条位置」「自定义位置」或点「在桌面上调整…」——只改所选中的那条边，其他边不受影响。每条边的 `align / offset / length` 分别保存在 `dock.edge_pos` 里（旧版配置会自动把原来的全局设置继承到四条边）。
- **在桌面上直接调整所选边**：点「在桌面上调整…」后，遮罩只显示当前选中的那条边的细条和轨道，拖动移动位置、拖两端改长度、点轨道定位都只作用于这一条边；其他边不会跟着动。设置页原来的小屏幕示意图已移除，自定义位置直接在桌面上拖即可。
- **说明箭头更小、展开不顶字**：可折叠说明的箭头按钮缩小为 16×16 小箭头，展开说明时标题文字保持原位不再向上移动。

### 3.5 新增

- **在桌面上直接调整细条位置 / 长度**：「贴边隐藏 → 自定义位置」新增 **在桌面上调整…** 按钮：点开后屏幕会盖上一层半透明遮罩，并在真实桌面的四条边缘（左 / 右竖向、上 / 下横向，只显示已启用的边）画出细条。直接拖动细条即可移动位置，拖动细条两端的白色把手即可调整长度，点击边缘轨道可把细条直接放到点击处；拖动时细条旁实时显示「起点 xx px · 长度 xx px」，修改立即生效并保存。按 Esc、点右键或关闭遮罩即完成。
- **小屏幕示意图支持四条边**：设置页里的示意图升级为整块屏幕的四边示意（左 / 右竖向 + 上 / 下横向同时显示），任意一边都可以拖动移动、拖两端改长度或点边缘定位；未启用的边会变暗且不可拖动。（3.6 起已移除该示意图，改为先选一条边再在桌面上直接调整。）
- **设置页说明文字默认收起**：所有设置项的详细说明默认折叠，标题右侧有一个 ▸ 小箭头（点箭头或点标题都可以展开 / 收起说明），页面更紧凑清爽。
- **颜色选项更直观**：「我的细条颜色（自定义颜色）」改为带色块和色值（如 `#29F1FF`）的颜色按钮，点击即可选色；「细条配色模式」选项明确为 **自定义颜色（使用我的颜色）/ 跟随软件图标（自动取色）**；「按软件自定义细条颜色」每行的颜色按钮也显示色值或「自动取色」。

### 3.4 新增

- **细条位置 / 长度自由拖动**：在「贴边隐藏 → 细条位置」里新增 **自定义位置（可拖动）**，下方有一张屏幕边缘示意图：直接拖动细条可沿边缘自由移动位置，拖动细条上下两端的把手可调整长度（最小 40px，拖长度时会自动切到「自定义」长度模式），也可以点击轨道空白处把细条直接放到那里；位置数值（`strip_offset`）也可以手动填写，修改后立即生效。细条不与窗口对齐时沿用 3.3 的规则：窗口弹出后一直保持展开，直到鼠标移到窗口上再从窗口移开才收起。
- **细条配色模式**：新增「细条配色模式」——**固定颜色**（所有窗口使用默认细条颜色）或 **跟随软件图标（自动取色）**：提取每个窗口图标的主色，自动生成柔和（模糊）的同色系颜色作为细条颜色，同一软件颜色一致（按进程缓存）。
- **按软件自定义细条颜色**：「按软件自定义细条颜色」卡片里可从运行中的应用添加软件，每个软件可单独选择 **自定义颜色**（手动选色）或 **自动（图标主色）**（实时预览该软件图标取出的颜色），未列出的软件继续使用全局配色模式；点右侧删除按钮即可移出名单。取色算法在原生线程与设置页预览中共用（`ef2/colorutil.py`），预览颜色与实际细条颜色一致。

### 3.3 新增

- **拖拽时实时显示磁吸距离预览**：拖动任意窗口（包括已停靠窗口）靠近启用的停靠边时，屏幕上会持续显示磁吸范围预览（磁吸区 + 最外侧系统分屏保留区），离开磁吸区或松开鼠标后自动隐藏；拖动过程中修改磁吸距离 / 保留区数值，预览会即时更新。
- **细条位置可选**：细条不再只能跟着窗口居中，可在「贴边隐藏 → 细条位置」里选择 **跟随窗口（默认）/ 靠上·靠左 / 居中 / 靠下·靠右**（自定义细条长度时生效），左 / 右边缘对应上中下，上 / 下边缘对应左中右；鼠标唤出热区会跟着细条位置走。选「跟随窗口」以外的位置时，细条和窗口不再对齐：窗口从细条弹出后会一直保持展开，直到鼠标移到窗口上，再从窗口移开才收起（移出时窗口滑过中间区域不会重新弹出）。
- **新手引导**：首次使用（或开启「启动时显示新手引导」）时，启动后弹出分步向导，每一步只介绍一个功能（快捷键停靠、边缘细条、拖拽停靠与磁吸预览、弹出曲线、细条位置、置顶、自动贴边、在线更新等），点「下一步」逐个查看，可「上一步」「跳过」，最后一步点「开始使用」。底部默认勾选「不再提醒（下次启动不再显示本引导）」，取消勾选则下次启动仍会显示。之后可在「设置 → 新手引导」重新打开。
- **在线更新提醒与软件内更新**：启动后自动在后台检查 GitHub Releases 是否有新版本（可在设置里关闭或手动「检查更新」）。发现新版本时，主窗口可见会弹出更新对话框（当前版本 / 最新版本 / 发行说明 / 下载页链接），窗口隐藏在托盘时则用托盘气泡提醒。Release 附带 zip 更新包时，点「立即更新」会在软件内下载、解压，并自动关闭程序、替换文件、保留 `config.json` 后重新启动；3.6 起更新前还会把已停靠窗口的状态写入 `docked_state.json` 并在更新后自动恢复；没有附带更新包或下载失败时，自动打开 GitHub 下载页手动下载。

### 其他

- **一键置顶**：`Ctrl+Alt+T` 切换当前窗口置顶，屏幕中间显示状态提示；支持「自动置顶」应用名单。
- **自动贴边的应用**：从运行中的应用里选择名单并指定停靠边缘，名单内的应用每次打开或切到前台都会自动贴边。
- **已停靠窗口管理**：在「贴边隐藏 → 贴边应用」里管理贴靠的应用；在「在桌面上调整…」的覆盖层里切换停靠边缘（左 / 右 / 上 / 下）；已停靠窗口可直接拖标题栏或边框调整位置、大小，停靠状态保持不变。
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
- **软件内更新**：Releases 中若附带 `侧签MarginTab-x.y-便携版.zip` 附件，3.3 及以上版本可在更新对话框里点「立即更新」自动下载替换并重启；更新只会覆盖程序文件，同目录的 `config.json` 会保留。3.6 起更新前会把已停靠窗口的位置 / 大小 / 停靠边 / 收起状态 / 颜色保存到 `docked_state.json`，更新后新版本启动自动恢复这些窗口的停靠状态。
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
  updater.py            在线更新：查询 GitHub Releases、下载 zip、生成替换并重启的批处理脚本
  easing.py             弹出曲线：9 条内置曲线 + 用户自定义 cubic-bezier
  colorutil.py          图标主色提取与柔和细条颜色生成（原生线程与设置页预览共用）
  hotkeys.py            快捷键字符串 <-> 修饰键 / 虚拟键
  apps.py               枚举运行中的应用
  bridge.py             Qt 信号桥
  ui/
    widgets.py          Card / Row（可折叠说明）/ 颜色按钮 / 曲线预览与自定义曲线编辑器 / 按边桌面调整覆盖层 / HUD / 新手引导 / 更新对话框 / 图标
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
| `dock.keep_position` | 展开时回到停靠前的位置（窗口离开边缘，边缘到窗口的空隙不算窗口的一部分） | `true` |
| `dock.edge_switch_pct` | 拖动已停靠窗口时换边的阈值（屏幕宽 / 高的百分比） | `12` |
| `dock.strip_length_mode` | 细条长度模式：`custom` / `full` / `window` / `none` | `custom` |
| `dock.edge_pos` | 每条边独立的细条位置 / 长度：`{"left"/"right"/"top"/"bottom": {"align", "offset", "length"}}`；旧配置缺少时自动继承 `strip_align` / `strip_offset` / `strip_length` | 四条边继承全局值 |
| `dock.strip_align` | 全局细条位置（旧字段，兼容用；新版本以 `edge_pos` 为准）：`window`（跟随窗口）/ `start`（靠上·靠左）/ `center`（居中）/ `end`（靠下·靠右）/ `custom`（自定义位置，使用 `strip_offset`） | `window` |
| `dock.strip_offset` | 全局细条起点距屏幕顶部（左右边缘）/ 距屏幕左侧（上下边缘）的像素值（旧字段，兼容用；新版本以 `edge_pos` 为准） | `0` |
| `dock.strip_color` | 默认细条颜色 | `#29F1FF` |
| `dock.strip_color_mode` | 细条配色模式：`fixed`（固定颜色）/ `auto`（跟随软件图标主色自动取色） | `fixed` |
| `dock.app_colors` | 按软件自定义细条颜色：`{"进程名.exe": "#RRGGBB" 或 "auto"}`，`auto` 表示该软件按图标主色取色；优先于全局配色模式 | `{}` |
| `dock.app_styles` | 按软件保存的细条样式：`{"进程名.exe": {"strip_opacity", "visible_pixels", "strip_length_mode", "hide_taskbar", "edge_pos": {"left"/"right"/"top"/"bottom": {"align", "offset", "length"}}}}`；未设置的项继承全局值，`hide_taskbar` 为 `true` 时该软件停靠期间不在任务栏显示按钮 | `{}` |
| `docked_state.json`（同目录，临时文件） | 软件内更新前由旧版本写入：已停靠窗口的 pid / 进程 / 停靠边 / 位置大小 / 原始位置 / 是否收起 / 细条颜色；新版本启动恢复后自动删除 | 无 |
| `dock.reveal_zone` | 边缘唤出热区（px） | `15` |
| `dock.hide_delay_ms` | 鼠标移出后延迟收起（ms） | `280` |
| `dock.animation_ms` | 弹出 / 收回动画时长（ms） | `230` |
| `dock.reveal_curve` | 弹出曲线：内置 id（如 `smooth`、`bounce`）或 `custom:<id>` | `smooth` |
| `dock.custom_curves` | 自定义曲线列表：`{id, name, p1:[x,y], p2:[x,y]}` | `[]` |
| `hotkeys` | 各项全局快捷键 | 见上表 |
| `auto_dock` | 自动贴边应用名单 | `[]` |
| `excluded` / `kept` | 不拦截 / 强制管理的窗口类名 | `[]` |
| `autostart` | 开机自启 | `false` |
| `show_onboarding` | 启动时显示新手引导（在引导里勾选「不再提醒」会自动关闭） | `true` |
| `check_updates` | 启动时自动检查更新 | `true` |
| `update_repo` | 检查更新所用的 GitHub 仓库（`owner/repo`） | `aowana/MarginTab` |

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

**MarginTab** is a Windows desktop utility that tucks any window into the edge of the screen: press a global hotkey to dock the active window, it slides off-screen leaving a thin colored strip, and pops back out when the mouse touches the strip or screen edge. It keeps Windows Snap intact (the outermost pixels are reserved for Aero Snap), shows a live magnet-distance preview while you drag a window near an edge, lets you drag or resize docked windows without losing the dock, lets you place the strip at the window / top / centre / bottom of the edge or drag it freely anywhere along the edge (including resizing it with the handles), and ships with AE-style reveal curves (Cubic / Expo / Quint / Circ / Easy Ease / Linear / Back / Elastic / Bounce) plus user-defined cubic-bezier curves. Version 3.3 adds a first-run onboarding guide and built-in update checks (one-click in-app update from GitHub Releases when a zip asset is attached, otherwise opens the release page); version 3.4 adds free strip positioning / resizing and per-app strip colours — a fixed colour per app or a soft colour derived automatically from the app icon's dominant colour; version 3.5 adds a full-screen desktop overlay where you drag the real screen-edge strips directly, collapsible setting descriptions, and clearer custom-colour buttons showing the hex value; version 3.6 remembers every docked window (position / size / edge / hidden state / colour) across in-app updates and restores it on first launch of the new version, lets each of the four edges keep its own strip length / alignment / offset (adjusted one edge at a time, with the desktop overlay showing only the selected edge; the mini screen map was removed), and makes the description chevron smaller without shifting the title text; version 3.7 localises every dialog into Chinese, starts the dock page empty until you pick a running app to dock and then shows a per-app settings card, stores the strip colour / opacity / thickness / length mode / per-edge position per app (`dock.app_styles`) with a desktop overlay that switches edges and drags position, length and thickness, and adds a per-app switch to hide the docked app from the taskbar; version 3.8 docks the picked app's windows immediately (fixing a coalesced-config bug), syncs the edge chosen in the desktop overlay back to the app's dock edge and its docked windows, centres the overlay hint panel, shows the magnet preview only when the cursor is within twice the magnet distance of a screen edge, and removes the old docked-windows card; version 3.9 makes the desktop-overlay finish (right-click / Esc) commit position / length / thickness / edge synchronously and really move docked windows (including minimized or collapsed ones) to the newly chosen edge, hides the taskbar button of a minimized window too, keeps minimized docked windows docked across config changes, and drops the old "red box" rule: once the cursor has reached the window, leaving it - even into the gap between the screen edge and the window - collapses it again; version 4.0 makes windows slide out and back diagonally when the strip is not aligned with the window; version 4.1 aims that diagonal slide straight at the window centre (the hidden position sits fully off-screen on the line from the strip centre through the window centre), stops other windows being minimized or closed from popping out a collapsed docked window (Windows handing the foreground to it as a fallback is ignored and focus is released), and makes clicking the taskbar button / thumbnail / Alt-Tab entry of a collapsed docked app reveal it in front and keep it open until the cursor reaches it or another window takes focus. Version 4.2 fixes the oversized empty gap inside the pin-page card (cards and rows now keep their natural height instead of stretching over the viewport) and swaps the preview button and the magnet-distance spin box on the drag-docking row so the spin box lines up with the other value boxes. Built with Python, PySide6 and PySide6-Fluent-Widgets.

Licensed under GPL-3.0. Special thanks to [EdgeFlow](https://github.com/VeiQiuLab/EdgeFlow) (MIT) for the design inspiration.
