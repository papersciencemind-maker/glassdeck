# GlassDeck

[English](README.md) · [Tiếng Việt](README.vi.md) · [日本語](README.ja.md) · **简体中文** · [한국어](README.ko.md)

为 **Linux Mint（Cinnamon、X11）** 打造的 macOS 风格控制中心。使用 Python + GTK3 编写，运行无需 root 权限。

<p align="center">
  <img src="docs/images/panel-main.png" width="280" alt="GlassDeck panel">
  <img src="docs/images/color-filters.gif" width="520" alt="Color Filters: choosing Red–Green correction">
</p>

## 安装

从[最新版本](https://github.com/papersciencemind-maker/glassdeck/releases/latest)下载 `.deb` 并安装：

```bash
sudo apt install ./glassdeck_1.31.0_all.deb
```

然后把鼠标指针移到屏幕右上角，或点击面板上的 GlassDeck 图标即可打开。

## 1. 与 macOS 控制中心的对应关系

基于 macOS Ventura / Sonoma / Sequoia 的对比：

| macOS | GlassDeck |
|---|---|
| 从菜单栏右侧的图标打开，面板出现在**右上角** | 鼠标移到右上角即可**立即打开**（触发角）。也可以点击面板图标或运行 `glassdeck --toggle` |
| 圆角面板，"Vibrancy" 材质 | **Solid** 材质（Transparent 暂时搁置，见 `experimental/`） |
| 圆角模块，四列网格布局 | 相同布局 |
| 连接大方块：Wi‑Fi、蓝牙、隔空投送。点图标开关，点文字打开详细列表 | Wi‑Fi、蓝牙、**飞行模式**（Linux 没有隔空投送）。点击文字打开网络或设备列表 |
| 专注模式（勿扰）、台前调度、屏幕镜像 | Focus（关闭 Cinnamon 通知）、**深色模式**、**Night Light（夜间模式）** |
| 带图标的粗"显示器"和"声音"滑块 | 相同，并增加**麦克风**滑块。点图标静音，点 `›` 选择输出或输入设备 |
| Wi‑Fi 页面也列出 VPN 和有线网络 | Wi‑Fi 页面有 **Ethernet** 和 **VPN**（开/关），仅在存在时显示。VPN 连接时 Wi‑Fi 行会显示"· VPN" |
| 按应用调节音量 | 声音页面（`›`）中的 **Applications**：每个正在播放的应用各有一个音量滑块，点图标可将该应用静音 |
| 蓝牙模块列出附近可连接的设备 | 蓝牙页面的 **Scan for Devices** 会在 *Other Devices* 中列出附近设备（30 秒后自动停止）。点击即可配对并连接；PIN 输入窗口由 blueman 弹出 |
| AirPods / 蓝牙设备电量 | 从 BlueZ 读取蓝牙设备电量，显示在蓝牙行和设备列表中 |
| "编辑控制"：选择显示哪些模块及顺序 | **Edit Controls…**：显示/隐藏每个方块，调整模块顺序 |
| 全屏视频或游戏时触发角不响应 | 相同（可在设置中关闭） |
| 正在播放：封面、标题、播放按钮 | 通过 MPRIS 读取（Spotify、Chrome、Brave、Firefox、VLC、Rhythmbox 等）。点击可跳转到正在播放的应用。带有该应用自己的音量滑块，点 **×** 可隐藏，直到再次开始播放 |
| 辅助功能：色彩滤镜（灰度、色盲校正） | **Color Filters** 方块：像纸一样的黑白屏幕，适合写作和阅读；或为红绿色盲、蓝黄色盲校正颜色。见 [Color Filters](#color-filters) |
| 屏幕镜像、外接显示器 | **Displays** 方块（或 Display 旁边的 ›）：*Laptop Screen Only*、*Duplicate*、*Extend*、*Second Screen Only*。见 [Displays](#displays) |
| 其他模块：键盘亮度、电池等 | 键盘背光、Keep Awake（防止休眠）、截图、锁屏、电池电量 |
| 点击外部或按 Esc 关闭；淡入并轻微滑动 | 相同 |

## 2. 外观

目前只有 **Solid**：不透明背景，最易阅读。外观可选 **浅色 / 深色 / 自动**。自动会跟随 GTK 主题：按主题实际的明暗和强调色显示，切换主题后立即生效（你自己选的强调色会保留）。

**Transparent** 暂时搁置，因为 Cinnamon 还不能对窗口背后做实时模糊。代码仍保留，可通过 `GLASSDECK_EXPERIMENTAL=1` 启用。见 [experimental/README.md](experimental/README.md)（英文）。

## 3. 安装方式

使用发布版的 `.deb`（全系统安装）：见上方"安装"。自行构建 `.deb`：

```bash
./packaging/build-deb.sh                      # 生成 dist/glassdeck_<version>_all.deb
sudo apt install ./dist/glassdeck_1.31.0_all.deb
```

软件包安装到 `/usr/lib/glassdeck`，提供 `/usr/bin/glassdeck` 命令，并通过 `/etc/xdg/autostart` 在登录时启动。卸载：`sudo apt remove glassdeck`。如果色彩滤镜已开启，请先关闭（或在 *系统设置 › 扩展* 中停用 *GlassDeck Color Filters*），否则屏幕会一直保持滤镜效果。

**更新：** 手动安装的 `.deb` 不在更新管理器的管理范围内，所以 GlassDeck 每天检查一次 GitHub。有新版本时，面板底部会出现 **Update available** 横条：点击后 GlassDeck 会下载新的 `.deb`，进行校验（GitHub 的 SHA-256、包名和版本），询问密码后安装，并以新版本重启。点 **×** 可隐藏横条，直到下一个版本。*Edit GlassDeck… › Updates* 中有 **Check Now** 按钮和关闭每日检查的开关。检查时不会发送任何个人数据，但 GitHub 能看到你的 IP 地址。（1.11 之前的版本不会检查，需要手动更新一次。）

也可以不用软件包，只为当前用户安装：

```bash
./install.sh
```

脚本会把 GlassDeck 复制到 `~/.local/share/glassdeck`，创建 `~/.local/bin/glassdeck`，添加到应用菜单，开启**登录时启动**并立即运行。不想登录时启动可用 `./install.sh --no-autostart`。卸载用 `./uninstall.sh`（加 `--purge` 同时删除配置）。

所需库（Linux Mint 已预装）：`python3-gi`、`gir1.2-gtk-3.0`、`python3-gi-cairo`、`gir1.2-xapp-1.0`、`python3-xlib`。使用的系统工具：`nmcli`、`bluetoothctl`、`rfkill`、`pactl`、`gnome-screenshot`。缺少某个工具时，对应的控件会被隐藏。

> ⚠️ **触发角冲突：** 如果 Cinnamon 为右上角设置了动作（例如 Scale），它会先于 GlassDeck 执行。可在 **Edit GlassDeck…**（有专门按钮）或 *系统设置 › 触发角* 中关闭。

## 4. 使用

打开面板的方式：

- 鼠标碰到右上角：面板立即打开。如果怕误触，可在 Edit GlassDeck… 中选择 *Hold*，需要在角落停留 N 秒才会打开（会显示一个小进度环）。
- 点击 Cinnamon 面板上的 GlassDeck 图标。
- 运行 `glassdeck --toggle`。可在 *键盘 › 快捷键 › 自定义* 中绑定按键。

其他命令：

```
glassdeck                    后台运行（守护进程）
glassdeck --toggle | --show | --hide
glassdeck --grayscale          开启/关闭色彩滤镜
glassdeck --page wifi|bluetooth|sound|mic|settings|edit
glassdeck --mode matte
glassdeck --trigger hotcorner|dwell|off   (hotcorner = 立即打开)
glassdeck --quit
```

设置位于面板的 **Edit GlassDeck…** 中：

- 材质、外观
- 角落触发方式（*Instant* = 立即打开，*Hold* = 停留 N 秒，*Off* = 关闭）
- 停留时间
- 显示/隐藏面板图标
- 登录时启动
- 有全屏应用时忽略角落
- **Edit Controls…**：显示/隐藏每个方块（Airplane Mode、Focus、Dark Mode、Night Light、Keyboard Brightness、Keep Awake、Color Filters、Displays、Screenshot、Lock Screen、Battery），调整模块顺序（Display、Sound、Microphone、Now Playing、Quick actions）。带重置按钮。

面板打开时，一切都随系统事件实时更新：音量键、插入耳机、蓝牙连接、切歌等。没有定时轮询。面板关闭后，监视进程（`pactl subscribe`、`nmcli monitor`、`rfkill event`）也会停止。 面板打开时，音量、静音、麦克风静音和亮度按键（Fn+F 键或音量旋钮）仍然有效，滑块会随按键立即移动。

### 键盘快捷键

在 *Edit GlassDeck… › Keyboard Shortcuts…* 中，可为以下操作设置快捷键：打开／关闭面板、Displays 页面、颜色滤镜开关、各个滤镜（灰度和三种色盲校正）、Night Light、Dark Mode、Focus、Keep Awake。点击某一项后按下组合键（含 Ctrl、Alt 或 Super）；Backspace 删除。**Use suggested shortcuts** 为未设置的项填入建议快捷键，已被占用的会跳过。在你选择之前不会绑定任何按键。它们是普通的 Cinnamon 自定义快捷键，面板关闭时也有效。该页面还会显示截图快捷键（Print 等，由 Cinnamon 管理）。

也可以在终端使用：`glassdeck --filter grayscale|deutan|protan|tritan|crt`、`glassdeck --do dark|night|focus|awake`、`glassdeck --page display`。

**带编辑器的截图。** 点击截图图块（或运行 `glassdeck --snip`，或在快捷键中为*带编辑器的截图*设置按键；系统自带的截图快捷键保持不变）即刻冻结屏幕：拖出矩形后用毛玻璃工具栏绘制：直线、箭头、矩形、实心框、椭圆、实心椭圆、画笔、荧光笔（**画笔**或**形状**）、文字、步骤编号和马赛克。绘制时按住 **Ctrl** 可画正方形、正圆，直线和箭头则为水平、垂直或 45°。*线条样式*可将直线、箭头、边框和画笔设为实线、虚线、点线、点划线，或由爱心、花朵、星星等组成。选区旁的侧边卡片提供 18 种预设颜色、完整取色器、**不透明度**和**大小**滑块（鼠标滚轮也可调整大小）、**图层**开关、**圆角**开关（保存、复制和固定的截图使用 squircle 圆角，默认直角）以及图层列表。开启图层后，每个图形独立保留：可在列表中隐藏、删除、选择和调整顺序，按住 **Ctrl 并拖动**图形即可移动，或用*编辑图形*修改样式；关闭图层则像 Flameshot 一样直接画在图上。Enter 复制，Ctrl+S 保存到图片文件夹，图钉按钮将截图悬浮在屏幕上，Ctrl+Z / Ctrl+Shift+Z 撤销与重做，Ctrl+A 选择整个屏幕，空格或右键隐藏面板，F1 切换屏幕提示，Esc 取消。绘制时工具栏会自动让开，选区过大时侧边卡片会停靠在屏幕边缘。右键图块可选择全屏 / 窗口 / 选区。可在设置中关闭*区域截图使用编辑器*，恢复普通区域截图。

**窗口截图。** 在截图界面按住 **Alt** 单击某个窗口即可选中它（截取该窗口本身，即使部分被其他窗口遮挡）。

**编辑器。** 通过*在编辑器中打开*（截图界面的侧边卡片，或固定图片的菜单）在独立窗口中打开截图，图层仍可编辑：添加背景（彩色抽象、黑、灰、白、自定义颜色、无背景，或您所选文件夹中的图片），调整边距和圆角，添加标题和说明，然后复制、保存、另存为或固定。按住 Ctrl 会在图形上显示移动图标；选中的图形带有缩放手柄。固定图片提供右键菜单（复制、另存为、置顶/取消置顶、隐藏、全部关闭）。

### Color Filters

就像手机上的 *辅助功能 › 色彩滤镜*。**单击** **Color Filters** 方块开关滤镜；**右键单击**可以选择滤镜类型和强度：

- **Grayscale**：黑白。
- **Red–Green**（红绿）：两种，*Deuteranomaly*（绿色弱，最常见）和 *Protanomaly*（红色弱）。
- **Blue–Yellow**（蓝黄）：*Tritanomaly*（蓝色弱）。
- **CRT monitor**（CRT 显示器）：扫描线、荧光条纹和渐暗的四角，重现老式屏幕，适合复古游戏，全屏游戏也有效。[共有九种可选](#crt-显示器)。

<img src="docs/images/panel-filters.png" width="300" alt="The Color Filters page">

#### Grayscale

<img src="docs/images/grayscale.gif" width="640" alt="Turning on Grayscale from the panel">

Grayscale 会把整个屏幕变成黑白。吸引目光的是颜色：红色的通知角标、鲜艳的图标、五彩的缩略图。去掉颜色，屏幕安静下来，文字就浮现出来。

- **写作：** 像纸一样朴素的页面，分散注意力的东西更少。
- **阅读文档和 PDF：** 更接近读纸质书或墨水屏，长时间阅读也不容易累眼。
- **夜晚放松：** 与 Night Light 一起使用，屏幕更柔和、刺激更少。
- **检查设计：** 一眼看出没有颜色时文字和形状是否依然醒目（对比度 / 明暗检查）。

#### CRT 显示器

老游戏是为当年的屏幕绘制的。这个滤镜把那种屏幕带回来，可覆盖游戏和模拟器，窗口或全屏均可。

<img src="docs/images/crt-before-after.jpg" width="830" alt="同一瀑布的清晰像素与 CRT 滤镜对比：条纹变成透明的水">

**主机接电视**做的正是老电视视频线所做的事：把画面横向模糊约两个游戏像素。许多老游戏只隔列绘制瀑布或阴影，靠的就是这种模糊；在如今的屏幕上看到的是条纹，在这里又能透过水看到后面。

<img src="docs/images/panel-crt.png" width="260" align="right" alt="颜色滤镜页面中的 CRT 部分">

**游戏像素大小**需要与游戏匹配。全屏主机游戏大多用「自动」即可；在窗口中，请拖动滑块直到条纹消失。

其他种类：

- **标准显像管**：扫描线和荧光条纹，略带辉光
- **街机**：深扫描线，色彩鲜艳
- **家用电视**：柔和，颜色略微渗开
- **老旧电视**：褪色、重影、四角较暗
- **电脑显示器**：最细腻，最易阅读
- **黑白电视**、**绿色终端**和**琥珀色终端**：单色

在终端中：`glassdeck --crt blend`（或 `classic`、`arcade`、`tv`、`worn`、`pc`、`bw`、`green`、`amber`）开启，`glassdeck --filter crt` 切换开关。

<br clear="right">

<img src="docs/images/crt-kinds.jpg" width="830" alt="九种 CRT">

<img src="docs/images/crt-scenes.jpg" width="830" alt="九种 CRT">

*画面中的场景是为说明而绘制的，并非真实游戏。请关闭模拟器自带的 CRT 或平滑滤镜，以免两种效果叠加。*

#### 色盲校正

大约每 12 名男性和每 200 名女性中就有 1 人会把某些颜色看成相似的：多为红和绿，少数为蓝和黄。校正滤镜会把这些颜色拉开，让它们在图表、地图、状态灯、代码高亮和游戏中更容易区分。选择适合你眼睛的类型，再调节强度，直到容易混淆的颜色看起来明显不同。

![Before and after: a red–green chart as seen with red–green color blindness, without and with the filter](docs/images/colorblind-before-after.png)

它不能恢复正常的色觉，也会让其他颜色略有偏移。这是新功能，特别欢迎色盲用户反馈（见 [欢迎反馈](#8-欢迎反馈)）。

滤镜开启后会一直保持，直到你关闭，重新登录也不变。`glassdeck --grayscale` 可以开关所选的滤镜，所以可以在 *键盘 › 快捷键 › 自定义* 中为它绑定按键。

效果由 Cinnamon 的合成器绘制（首次使用时，GlassDeck 会安装并启用一个小型 Cinnamon 扩展）。不会改动色彩配置文件 / 校色和 Night Light。鼠标指针不受滤镜影响，部分全屏游戏或视频也可能不受滤镜影响。

配置保存在 `~/.config/glassdeck/config.json`，其中还有 `corner_size`、`accent` 和 `show_dwell_indicator`。

资源占用：内存约 60–75 MB，空闲时 CPU 接近 0%。

### Displays

连接外接显示器或投影仪时使用，类似 Windows 的 Win+P。点击 **Displays** 方块（或 *Display* 旁边的 **›**），然后选择：

- **Laptop Screen Only**：关闭其他屏幕。
- **Duplicate**：所有屏幕显示相同画面，使用它们共同支持的最大分辨率。适合演示。
- **Extend**：另一块屏幕作为扩展桌面，位于笔记本屏幕右侧。
- **Second Screen Only**：关闭笔记本屏幕。

之后 Cinnamon 会询问 *Keep these display settings?*。如果不回答，几秒后会自动恢复，所以投影仪没有画面时也不会被困住。Cinnamon 会为每台显示器记住你的选择。要调整位置或分辨率，请用页面底部的 **Display Settings…**。

## 5. 浏览器扩展：跳转到正在播放的标签页

> **目前已隐藏。** 默认情况下，点击 Now Playing 只会把浏览器窗口调到前台。要试用下面的功能，请用 `GLASSDECK_EXPERIMENTAL=1` 运行 GlassDeck。

点击 Now Playing 会把正在播放的应用调到前台。对于浏览器，安装 **GlassDeck Media Bridge** 扩展后可以切换到正确的标签页（例如正在播放的 YouTube 标签页）。支持 Chrome、Brave 及其他基于 Chromium 的浏览器。

**工作原理：**

- GlassDeck 在 `127.0.0.1:47819` 上运行 WebSocket 服务器。
- 扩展连接到该服务器。不是来自正确扩展 ID 的连接会被拒绝，因此网页无法调用它。
- 点击 Now Playing 时，GlassDeck 把曲名发给扩展；扩展找到正在播放的标签页并切换过去，然后 GlassDeck 把浏览器窗口调到前台。
- Flatpak 版 Brave 无法使用常规的"原生消息"，但有网络权限，因此同样可用。

**安装扩展**（每个浏览器一次）。GlassDeck 会把扩展复制到 `~/.local/share/glassdeck-browser-extension`。然后：

1. 打开 `chrome://extensions`（或 `brave://extensions`）。
2. 打开**开发者模式**。
3. 点击**加载已解压的扩展程序**并选择该文件夹。在文件选择框中按 `Ctrl+L` 并粘贴路径。

对于 **Flatpak 版 Brave**，请先授予该文件夹的读取权限，然后重启 Brave：

```bash
flatpak override --user --filesystem=~/.local/share/glassdeck-browser-extension:ro com.brave.Browser
```

可用 `glassdeck --extension` 检查连接，或查看 **Edit GlassDeck…** 中的 *Browser tab switching*。

## 6. 替换面板上的 Wi‑Fi、声音和蓝牙小程序

GlassDeck 已涵盖 Wi‑Fi 和声音小程序的功能，因此可以把这两个从 Cinnamon 面板上移除。建议保留电池小程序，以便随时看到电量。

对于蓝牙，**不要移除 blueman**：它负责配对窗口（PIN）和文件接收。只需用一个立即退出的空脚本 `~/.local/bin/blueman-tray` 隐藏它的图标。这只替换 blueman 的托盘图标，后台服务照常运行（需要 `~/.local/bin` 位于 `PATH` 的最前面）。

移除之前请先备份面板设置（`gsettings get org.cinnamon enabled-applets`），以便日后恢复。

## 7. 代码结构

```
bin/glassdeck          启动器
glassdeck/app.py       Gtk.Application（单实例）、命令行、触发角监视、托盘、caffeine、自启动
glassdeck/panel.py     面板窗口：cairo 绘制、Wi‑Fi/Bluetooth/Sound/Settings 页面、抓取输入与关闭
glassdeck/widgets.py   macOS 风格控件（方块、圆形按钮、滑块、分段控件）
glassdeck/style.py     按材质 × 外观生成的 CSS
glassdeck/live.py      基于事件的实时更新（pactl、nmcli、rfkill、D-Bus、gsettings）
glassdeck/backends.py  系统集成：nmcli、bluetoothctl、rfkill、pactl、gsettings、Cinnamon 与 UPower 的 D-Bus、MPRIS
glassdeck/bridge.py    浏览器扩展使用的 WebSocket 服务器
browser-extension/     "GlassDeck Media Bridge" 扩展（Chrome/Brave，MV3）
experimental/          搁置中的代码：Transparent、截图模糊
```

**限制：**

- 仅支持 X11。Cinnamon 默认使用 X11；在 Wayland 下无法读取全局鼠标位置。

## 8. 欢迎反馈

**作者已测试，欢迎更多反馈。** 这些功能在作者的电脑上运行良好；来自其他硬件的反馈会很有帮助：

- 连接 / 断开蓝牙设备，以及从 *Other Devices* 配对新设备
- 加入需要密码的新 Wi‑Fi 网络

**尚未测试。** 已经实现，但还没在真实硬件上试过：

- 连接 / 断开 VPN 和 Ethernet（Wi‑Fi 页面）
- 蓝牙设备电量（BlueZ `Battery1`）

**特别需要：色盲用户。** Red–Green 或 Blue–Yellow 滤镜是否让你更容易区分颜色？哪种类型和强度适合你？

请[提交 Issue](https://github.com/papersciencemind-maker/glassdeck/issues)，说明你尝试了什么以及结果如何。

## 9. 许可证

MIT — 见 [LICENSE](LICENSE)。
