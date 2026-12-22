# 蜘蛛纸牌 2.0

Python + Kivy 实现的跨平台蜘蛛纸牌。Windows、macOS、Linux 和 Android
共用规则引擎、自动求解器、存档格式和牌桌交互逻辑。

## 已有功能

- 单花色、双花色、四花色，下拉菜单切换。
- 鼠标拖动和触摸拖动共用一套交互。
- 单张牌、同花色连续多张牌可以整体移动。
- 手机触摸模式下点到连续牌组中任意一张都会自动选中整段，牌面显示
  “N 张可连移”，拖动时显示“松开放置 · N 张”。
- 右下角牌背就是发牌堆，牌背数量等于剩余发牌次数。
- 左下角显示已完成牌组，每完成一组增加一张对应花色的 A 牌。
- “求助”给出具体推荐步骤，同时高亮待移动牌组和目标牌。
- 后台自动求解；先使用快速的稳健策略，失败后自动改用保留更多牌堆
  机会的保守策略。找到完整路线后逐步执行，可以随时停止。
- 自动存档、手动存档、完整撤销历史和旧版 Tkinter 存档兼容。
- 中文字体随程序打包，不依赖系统字体是否包含中文。
- Windows 可执行文件、桌面窗口和 Android 启动器统一使用红蓝蜘蛛图标。

## Windows 绿色便携版（发给其他人用这个）

最终交付文件：

```text
release\SpiderSolitaire-Windows-Portable-x64.zip
```

这个 ZIP 已经包含 `SpiderSolitaire.exe`、`_internal`、Python 3.12
运行时、Kivy、SDL2、中文字体、程序图标和全部依赖。接收者不需要安装
Python，不需要联网，也不需要执行 `pip install`。

### 发送和运行步骤

1. 发送方发送整个
   `SpiderSolitaire-Windows-Portable-x64.zip`，不要从 ZIP 中单独拖出 EXE。
2. 接收者把 ZIP 完整解压到普通文件夹。
3. 进入解压后的 `SpiderSolitaire` 文件夹。
4. 双击 `SpiderSolitaire.exe`。

解压后的正确结构：

```text
SpiderSolitaire\
├─ SpiderSolitaire.exe
├─ README-PORTABLE.txt
└─ _internal\
   ├─ python312.dll
   ├─ kivy\
   └─ 其他运行依赖...
```

必须保留 `SpiderSolitaire.exe` 和 `_internal` 的相对位置，不能只复制
EXE。不要在 Windows 的压缩包预览窗口中直接运行，也不要把 EXE 单独移到
桌面。

如果出现以下错误：

```text
Failed to load Python DLL
...\_internal\python312.dll
LoadLibrary: The specified module could not be found.
```

表示接收者只拿到 EXE，或者没有把整个 ZIP 解压完整。重新发送完整 ZIP，
完整解压后再运行即可；这不是缺少 Python，也不需要安装额外环境。

绿色版适用于 Windows 10 / 11 x64。首次运行若出现 SmartScreen 提示，
可选择“更多信息”后确认运行。程序不向注册表或系统目录安装文件，存档写在
`%LOCALAPPDATA%\SpiderSolitaire`，删除便携版文件夹不会删除存档。

`release\SHA256SUMS.txt` 保存了压缩包的 SHA-256 校验值，可用于确认发送
和接收过程中文件没有被损坏。

## 直接运行

### Windows

项目已经在本目录创建 `.venv`。双击：

    启动蜘蛛纸牌.bat

启动器会依次尝试：

1. `dist\SpiderSolitaire\SpiderSolitaire.exe` 打包版。
2. `.venv\Scripts\pythonw.exe main.py` 源码版。
3. 系统 Python 3。

也可以在 PowerShell 中手动启动：

```powershell
.\.venv\Scripts\python.exe main.py
```

### macOS

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
./启动蜘蛛纸牌.command
```

也可以双击 `启动蜘蛛纸牌.command`。如果 macOS 阻止首次运行，在终端执行
`chmod +x 启动蜘蛛纸牌.command spider-solitaire.sh`。

### Linux

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
./spider-solitaire.sh
```

`spider-solitaire.desktop` 可作为桌面启动器模板。

## 打包

### Windows

```powershell
.\packaging\build_windows.ps1
```

产物：

```text
dist\SpiderSolitaire\SpiderSolitaire.exe
release\SpiderSolitaire-Windows-Portable-x64.zip
release\SHA256SUMS.txt
```

构建脚本会把 `packaging\windows_portable_README.txt` 复制到便携版目录，
文件名是 `README-PORTABLE.txt`，然后压缩整个目录并生成 SHA-256。

### macOS

必须在 macOS 上执行：

```bash
./packaging/build_macos.sh
```

产物为 `dist/Spider Solitaire.app` 和
`release/SpiderSolitaire-macos.dmg`。如需公开分发，设置
`CODESIGN_IDENTITY` 并完成 Apple 公证。

### Linux

```bash
./packaging/build_linux.sh
```

产物为 `release/SpiderSolitaire-linux-x64.tar.gz`，解压后可直接运行其中
的 `SpiderSolitaire`，不要求目标电脑预装 Python 或 Kivy。

### Android

Android 使用 Buildozer，必须在 Linux 或 Windows WSL 中构建：

```bash
./packaging/build_android_wsl.sh
```

配置位于 `buildozer.spec`，默认构建 ARM64 调试 APK。第一次构建会下载
Android SDK、NDK 和 python-for-android，占用空间较大。正式上架 Play
商店时还需要配置自己的签名密钥并构建 AAB。

已经构建好的 ARM64 调试安装包：

```text
release\spidersolitaire-2.1.1-arm64-v8a-debug.apk
```

该包使用 Android Debug 证书，可在 ARM64 真机上直接侧载；校验值保存在
`release\SHA256SUMS-Android.txt`。如果需要公开上架，应改用自有发布证书
重新构建签名的 AAB。

### 自动构建

`.github/workflows/build.yml` 可以在 GitHub Actions 中分别构建：

- Windows ZIP
- macOS APP 压缩包
- Linux 压缩包
- Android APK

## 存档位置

桌面版使用 `platformdirs` 选择系统标准目录：

- Windows：`%LOCALAPPDATA%\SpiderSolitaire`
- macOS：`~/Library/Application Support/SpiderSolitaire`
- Linux：`~/.local/share/SpiderSolitaire`
- Android：应用私有数据目录

其中 `autosave.json` 在每次操作后自动更新，`savegame.json` 对应“保存”
按钮。两个文件都包含局面、计时、难度、完成牌组花色和撤销历史。

## 快捷键

- `Ctrl+Z`：撤销
- `H`：求助
- `D`：发牌
- `N`：新游戏
- `F5` / `Ctrl+S`：保存
- `F9` / `Ctrl+O`：读取

## 项目结构

```text
main.py                    通用入口，也是 Buildozer 入口
spider_core/
  game.py                  纯规则引擎，无 GUI 依赖
  storage.py               跨平台原子存档
spider_solver.py           求助启发式与自动求解搜索
spider_ui/
  app.py                   应用、工具栏、后台求解、生命周期
  board.py                 响应式牌桌及鼠标/触摸交互
  widgets.py               Kivy 控件
  theme.py                 主题、字体与资源定位
assets/fonts/              Noto Sans CJK SC 与 OFL 许可证
packaging/                 各平台打包脚本和 PyInstaller spec
tests/                     规则、存档、求解器及交互回归测试
buildozer.spec             Android 构建配置
```

旧版 `spider_solitaire.py` 仍保留作兼容备份，新的启动器和打包流程均不再
依赖 Tkinter。

## 测试

```powershell
.\.venv\Scripts\python.exe -B -m pytest
```

测试覆盖牌数、发牌、撤销、多张牌整体移动、完成牌组花色、存档往返、
损坏存档拦截、旧存档兼容、求助建议、求解器超时不改牌局、完整解答回放、
触摸坐标换算和右下角牌背点击。
