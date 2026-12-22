蜘蛛纸牌 Windows 绿色便携版
============================

这是一个已经自带 Python、Kivy、中文字体和全部运行依赖的独立版本。
接收者不需要安装 Python，也不需要执行 pip install。

使用方法
--------
1. 发送方必须发送整个 ZIP 压缩包，不能只发送 SpiderSolitaire.exe。
2. 接收者把 ZIP 完整解压到一个普通文件夹。
3. 打开解压后的 SpiderSolitaire 文件夹。
4. 双击 SpiderSolitaire.exe 即可运行。

正确目录结构
------------
SpiderSolitaire\
├─ SpiderSolitaire.exe
├─ README-PORTABLE.txt
└─ _internal\
   ├─ python312.dll
   ├─ kivy\
   └─ 其他运行依赖...

重要说明
--------
- SpiderSolitaire.exe 和 _internal 文件夹必须一直放在一起。
- 不要把 EXE 单独复制到桌面或其他目录。
- 不要直接在压缩包预览窗口中运行，必须先完整解压。
- 如果出现“Failed to load Python DLL ... _internal\python312.dll”，
  说明接收者只拿到了 EXE，或 _internal 没有完整解压。
- Windows 10 / 11 x64 可以直接运行。
- 第一次运行若出现 SmartScreen 提示，可选择“更多信息”后确认运行。

存档位置
--------
自动存档：
%LOCALAPPDATA%\SpiderSolitaire\autosave.json

手动存档：
%LOCALAPPDATA%\SpiderSolitaire\savegame.json

删除程序文件夹不会删除存档。
