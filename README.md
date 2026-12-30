# M60 Studio

Makerdiary M60 键盘配套桌面应用(Python 3 + PySide6)。完整实施蓝图见 [PLAN.md](PLAN.md)。

## 运行

```bash
pip install -e .
python3 -m m60studio
```

依赖:Python ≥ 3.9、PySide6 ≥ 6.5、`mido` + `python-rtmidi`(MIDI)、`numpy`(内置合成器);串口功能直接使用系统 termios,无需 pyserial。也可直接 `pip install PySide6 mido python-rtmidi numpy`。

## 打包

```bash
./scripts/build_app.sh
open "dist/M60 Studio.app"
```

使用 PyInstaller 生成 macOS `.app`(约 128MB),已包含 `layers.json`、PySide6、mido/rtmidi 与 numpy。

## 当前进度

- **M0 骨架**:完成 —— 主窗口、侧边栏导航、10 个页面。
- **明暗主题(2026-12-29)**:完成 —— 右上角「暗色 / 亮色」开关,选择持久化到 `settings.json`;全应用色板与自绘控件随主题实时切换;诊断页按键三态在两种主题下均清晰可辨(未测试为虚线幽灵键)。
- **M1 打字统计与热力图**:完成(真实数据)——
  - `widgets/keyboard.py`:QPainter 自绘键帽,热力图 / 背光预览双模式,按压动画,本机敲击实时高亮与计数。
  - `widgets/statcards.py`、`widgets/bars.py`、`widgets/light_card.py`:指标卡、分时速度柱状图、TOP5、灯光与音乐卡片。
  - `core/device.py` + `core/protocol.py`:CIRCUITPY 挂载检测、固件版本读取、串口枚举;「从键盘同步」经 raw REPL 读取 NVM 热力图并解码。
  - `core/stats.py`:按日 JSON 存档(`~/Library/Application Support/M60Studio/stats/`)、今日/本周/自定义聚合、60 秒窗口 WPM 与专注计时、番茄钟计数。
  - 实时流式计数:固件桥输出按键事件,桌面端实时计数(与本地 Qt 事件去重);准确率暂按退格率估算。
  - 页面自适应:统计页使用紧凑布局 + 可滚动回退,1360×900 默认窗口无需拖动即可完整显示;仅当全库无任何真实记录时展示演示数据,空区间显示真实 0 值并带空态提示。
  - 热力图时间范围标注:今日显示 `YYYY-MM-DD 00:00 — 现在 HH:MM`,本周/自定义显示起止区间,NVM 同步显示累计口径与同步时间。
  - 键帽角标:橙色为导航/翻页/Tap-key 方向键,青色为 L1–L4、音量、宏等组合功能,可通过「功能标记」按钮整体开关。
  - 打字敲击音效:内置青轴/红轴/薄膜/木鱼 4 种运行时合成音色(可关闭),统计页键盘卡片与偏好设置均可切换。
- **M2 灯光与音乐**:完成 ——
  - 固件串口桥 `M60-Keyboard/firmware-config/m60studio.py`(配套固件仓库 [songshanyuwu/M60-Keyboard](https://github.com/songshanyuwu/M60-Keyboard),已同步到 CIRCUITPY):`L mode/bright/hue/sat/val/toggle/next/state`、`HEAT`、`FLUSH`、`K` 按键事件。
  - 灯光页:12 种固件灯效预设、亮度/饱和度/色相/速度滑块、固件同款算法实时预览、自定义预设保存与切换、节拍律动预览。
  - 音频律动:通过 QtMultimedia 捕获输入设备(自动优先 BlackHole / IdeaShare 等环回设备,也可选麦克风),按 RMS 电平实时调制键盘亮度;支持设备切换与电平显示。
  - 灯光配置导入导出已并入 M7 导入导出页。
- **M3 MIDI 和弦**:完成 ——
  - 和弦键盘:12 调 × 大小调 × 7 调内和弦 + 5 变化和弦,八度/转位,和弦/扫弦/琶音演奏。
  - 步进序列器:8 步循环、BPM、每步拍数、进行模板、写入/清空。
  - MIDI 输出:`mido` + `python-rtmidi`,默认虚拟端口「M60 Studio」,可选系统端口。
  - LED 指示:固件 `L midi <mask> r g b` 点亮数字行对应音高类键位,桌面预览同步。
  - 内置复音合成器(QtMultimedia QAudioSink + numpy):按下和弦垫直接发声,可开关/调音量;MIDI 端口仍同步输出。
  - 物理键盘触发:数字行 1–= 或 Q–] 映射 12 个和弦垫,按住发声、松开停止。
  - 钢琴模式(2026-12-30):和弦垫收缩为紧凑版,切换「和弦垫 / 钢琴」后可点击迷你钢琴键盘或按 autopiano.cn 习惯键位弹奏(A S D F G H J K L ; ' 白键、W E T Y U O P 黑键、Z/X 切换八度),支持复音、鼠标滑奏、MIDI 与 LED 同步。
- **M4 LED 游戏**:11 款完成 ——
  - 打地鼠、Simon Says、反应速度、极速连击、节奏点击、灯阵记忆、数灯、找不同、多目标、灭灯、极速十连。
  - 固件 `L leds` 直接点亮指定 LED、`L leds 0` 快速熄灭、`L restore` 恢复灯效;最高分存 `game_scores.json`(反应/极速十连按最短用时记录)。
- **M5 番茄钟**:完成 ——
  - 专注/休息时长(5–60 / 1–30 分钟)与循环次数(1–8)设置,自动保存到 `pomodoro.json`。
  - 开始/暂停/继续/重置/跳过;专注结束自动进入休息,完成设定循环后结束。
  - 键盘数字行 1–= 共 12 段 LED 倒计时进度,呼吸渐灭;最后 10% 暖橙提示;空闲/结束恢复原灯效。
  - 结束提醒:macOS 系统通知、提示音、键盘灯闪(均可在页面或偏好设置开关)。
  - 完成番茄数与专注时长写入按日统计,统计页「专注时长」卡片同步显示。
- **M6 数字小键盘层**:完成 ——
  - 在键盘示意图上拖动框选 4×4 区域(自动扩展/限制为 4×4),或点击任意键快速定位。
  - 16 个槽位可分别分配 0–9、+ - × ÷、.、Enter、=、Backspace、Tab、Esc;默认布局为 7 8 9 + / 4 5 6 - / 1 2 3 × / 0 . Enter ÷。
  - 固件 `StudioKeyboard.setup()` 追加 Layer 5;串口 `L numpad set/on/off/state/reload/dump` 运行时更新与切换。
  - 启动后选中键自动点亮青色背光,关闭恢复原灯效;配置写回 `CIRCUITPY/numpad.json`(重启后自动加载)。
  - 切换页面自动关闭数字层,避免与 MIDI/游戏/普通输入冲突。
- **M7 整体交互与收尾**:完成 ——
  - 布局总览:解析固件 `code.py` 的 5 层 keymap,改为地铁图式 5 层立体叠放视图(倾斜等距投影、同键上下对齐);点击任意层按键查看 5 层动作并用橙色虚线贯穿对应同键,实时设备状态。
  - 导入导出:一键备份/恢复统计、灯光预设、游戏记录、番茄钟、数字小键盘层与偏好设置。
  - 偏好设置:自动连接、结束提醒开关、启动页面、设备信息、数据目录、重置所有数据。
  - 打包:PyInstaller 脚本 `scripts/build_app.sh`,已生成 `dist/M60 Studio.app`。
  - 固件串口读取优化:一次排空可用字节 + 完整写入长命令,长指令延迟从数秒降至 0.1–0.2s。
- **键盘诊断(2026-12-29 合入)**:完成 ——
  - 按键状态图:按下 / 已释放 / 未测试;疑似连击键帽琥珀色描边 + 次数角标,悬停看统计,点击看详情。
  - 按键抖动诊断:同一键 down→up→down 间隔小于阈值(默认 50ms,可调 10–100ms)判为疑似连击;最近按键间隔、告警卡片与机械轴/磁轴排查建议。
  - 按键时序图:10s / 20s / 40s 窗口多按键逻辑分析仪样式(释放在上、按下在下)。
  - N 键无冲测试:按住数字行 1–0 统计同时按下峰值,M60 实测 6 键无冲。
  - HID 设备能力解析:IOKit 读取 M60 报告描述符,解析集合/报告/用途并校验 Keyboard、Consumer、Transport、Audio、GUI App Controls、Application Launch。
  - 数据源:复用主窗口共享的 `DeviceLink` 串口 K 事件;单测见 `tests/`(39 项)。

## 目录

```
m60-studio/
├── PLAN.md
├── pyproject.toml
├── m60studio_launcher.py
├── scripts/build_app.sh
└── m60studio/
    ├── __main__.py / app.py / mainwindow.py
    ├── theme.py / keyboard_layout.py / layers.json
    ├── core/       device.py、protocol.py、link.py、stats.py、settings.py、sounds.py、layers.py、light.py、audio.py、midi.py、synth.py、games.py、keymap.py、diagnostics.py、hid_info.py、m60_keys.py
    ├── widgets/    keyboard.py、piano.py、statcards.py、bars.py、light_card.py、icons.py、common.py、diag_keyboard.py、timing_chart.py、hid_dialog.py、chatter_dialog.py
    └── pages/      overview_page.py、stats_page.py、diagnostics_page.py、light_page.py、midi_page.py、pomodoro_page.py、games_page.py、numpad_page.py、transfer_page.py、prefs_page.py、placeholder.py
```
