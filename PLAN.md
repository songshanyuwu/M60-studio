# M60 Studio 开发计划

> M60 键盘配套桌面应用 · 本文档是唯一的实施蓝图,按里程碑顺序开发,不跳步。

## 1. 项目定位

- **目标**:为 Makerdiary M60(nRF52840,CircuitPython)打造 macOS 桌面伴侣应用,集打字统计、灯光音乐、MIDI、游戏、番茄钟、数字层配置于一体。
- **技术栈**:Python 3 + PySide6(Qt6)。理由:与键盘固件同语言;pyserial / CIRCUITPY 文件读写生态顺畅;QPainter 自绘满足键帽热力图全部视觉需求;打包 50–80MB。
- **运行环境**:macOS Intel,Python ≥ 3.9。
- **视觉基准**:全部配色、圆角、阴影参数照搬样张 `~/WorkBuddy/2026-12-24-12-53-45/m60-companion-preview.html`(设计尺寸 1360×900)。

## 2. 与键盘的通信通道(已验证)

| 通道 | 用途 | 说明 |
|---|---|---|
| `/Volumes/CIRCUITPY` U 盘 | 配置文件读写 | code.py 热重载;写 JSON 配置让固件读取 |
| USB 串口 REPL | 实时流数据 | 打字统计流、灯效指令、游戏事件 |
| `microcontroller.nvm` | 持久按键计数 | `keyboard.heatmap` memoryview,桌面端只读拉取 |

- VID/PID:0x2886/0xF002;固件 CircuitPython 6.0.0-alpha.1(较老,后续功能可能需评估升级)。
- 键盘侧已有:电源状态自动切灯效(USB→broadcast mode 7,电池→blackhole mode 8),`Backlight` 12 种模式。

## 3. 目录结构(规划)

```
m60-studio/
├── PLAN.md                    # 本文档
├── pyproject.toml             # 依赖:PySide6、pyserial(后续 minicyncopez 等)
├── m60studio/
│   ├── __main__.py            # 入口:python -m m60studio
│   ├── app.py                 # QApplication 初始化、全局样式表
│   ├── theme.py               # ✅ 已建:样张视觉参数 + heat_color()
│   ├── keyboard_layout.py     # ✅ 已建:60% 键位数据 + DEMO_HEAT
│   ├── core/
│   │   ├── device.py          # ✅ 设备发现:CIRCUITPY 挂载检测 + 串口枚举 + 固件版本
│   │   ├── keymap.py          # ✅ Qt 键码 → JS code 映射(本机敲击高亮)
│   │   ├── protocol.py        # ⏳ 通信协议:JSON 配置下发 / REPL 串口指令封装
│   │   └── stats.py           # ⏳ 打字统计数据源:NVM 拉取 + 串口流式累加
│   ├── widgets/
│   │   ├── keyboard.py        # ✅ ★ QPainter 键帽热力图组件(热力图/背光预览/按压态)
│   │   ├── statcards.py       # ✅ 顶部 4 张指标卡(WPM/准确率/击键/专注)
│   │   ├── bars.py            # ✅ 分时击键速度柱状图 + TOP5 榜
│   │   ├── light_card.py      # ✅ 灯光与音乐卡片(12 预设/主色/滑块,界面交互版)
│   │   ├── icons.py           # ✅ 线性图标绘制
│   │   └── common.py          # ✅ 卡片、分段控件、芯片标签等公共件
│   ├── pages/
│   │   ├── stats_page.py      # ✅ 打字统计页(M1,演示数据)
│   │   ├── placeholder.py     # ✅ 未实现模块占位页
│   │   ├── light_page.py      # ⏳ 灯光与音乐页(M2)
│   │   ├── midi_page.py       # ⏳ MIDI 和弦页(M3)
│   │   ├── games_page.py      # ⏳ LED 游戏页(M4)
│   │   ├── pomodoro_page.py   # ✅ 番茄钟页(M5)
│   │   ├── numpad_page.py     # ✅ 数字小键盘层页(M6)
│   │   ├── overview_page.py   # ✅ 布局总览页(M7)
│   │   ├── transfer_page.py   # ✅ 导入导出页(M7)
│   │   └── prefs_page.py      # ✅ 偏好设置页(M7)
│   └── mainwindow.py          # ✅ 主窗口:侧边栏导航 + 页面堆栈 + 设备状态栏
```

## 4. 视觉规范摘要(来自样张,详见 theme.py)

- 底色 `#07090d`,窗口渐变 `#14171f → #0b0d13`,卡片圆角 18px。
- 主色青 `#5ce1e6`、辅紫 `#a78bfa`、暖橙 `#ff6b45`、在线绿 `#34d399`。
- 键帽:圆角 10px;渐变 `#232938 → #181d29 → #12161f`;厚度投影 `0 4px #04060a`;柔影 9px/14px;顶部内高光;glint 顶部 42% 白色渐隐。
- 按压态:下移 3px + 亮度 1.3 + 青色外发光(rgba(92,225,230,.35)),150ms 复位。
- 热度色板 7 段:`#1b2436 → #1b4f9c → #1aa6c9 → #38d39f → #c8e063 → #ffb547 → #ff5a36`;叠层不透明度 = 0.08 + heat×0.9。
- RGB 背光模式:色相 = (196 + x×17 + y×46) % 360。
- 键位布局:标准 60%,15u 宽,5 行,已在 keyboard_layout.py 固化。

## 5. 里程碑

### M0 · 骨架(已完成)
- ✅ theme.py 视觉参数
- ✅ keyboard_layout.py 键位与演示热度
- ✅ pyproject.toml、app.py、mainwindow.py、侧边栏导航、占位页

### M1 · 打字统计与热力图(核心,第一个可用版本)
1. ✅ `widgets/keyboard.py`:QPainter 自绘键帽(渐变底、热度叠层、刻字、nav 角标、按压动画);支持热力图 / RGB 背光预览双模式;本机键盘敲击实时高亮(Qt 键码 → JS code 映射)。
2. ✅ `core/device.py` + `core/protocol.py` + `core/stats.py`:CIRCUITPY / 串口检测;串口 raw REPL 拉取 NVM 热力图并解码(COORDS 矩阵索引 → 61 键计数);本地实时 WPM / 专注计时。
3. ✅ `widgets/statcards.py` + `bars.py` + `pages/stats_page.py`:今日 / 本周 / 自定义时间段切换,指标卡、分时柱状图、TOP5、热力图均接真实数据;无数据时展示样张演示数据。
4. ✅ 数据本地存档:按日 JSON(`~/Library/Application Support/M60Studio/stats/YYYY-MM-DD.json`),可用 `M60STUDIO_DATA_DIR` 覆盖。
5. ✅ 串口实时流式计数:固件桥输出 `K <index> <pressed>` 事件,桌面端实时计数(与本地 Qt 事件 80ms 去重);准确率暂按退格率估算。

### M2 · 灯光与音乐(已完成)
- ✅ 固件串口桥 `M60-Keyboard/firmware-config/m60studio.py`:灯效指令、实时按键事件、`HEAT`/`FLUSH` 热力图读取;已同步到 CIRCUITPY。
- ✅ 12 种固件灯效预设(Backlight mode 0–11)、亮度/饱和度/色相/速度滑块,经串口实时下发;桌面端按固件同款算法预览。
- ✅ 自定义预设保存/切换(`~/Library/Application Support/M60Studio/light_presets.json`)。
- ✅ 节拍律动预览(按节拍调制亮度并下发)。
- ✅ 音频律动:QtMultimedia 捕获输入设备(优先 BlackHole/IdeaShare 等环回设备,可选麦克风),RMS 电平实时调制亮度;打包已加麦克风权限说明。
- ✅ 灯光配置导入导出 JSON(已并入 M7 导入导出页)。

### M3 · MIDI 和弦键盘(已完成)
- ✅ 和弦理论:12 调 × 大小调 × 7 个调内和弦 + 5 个变化和弦(共 12 个和弦垫),八度/转位/和弦/扫弦/琶音。
- ✅ 步进序列器:8 步循环、BPM 60–180、每步 1/2/4 拍、8 种进行模板、写入选中步/清空。
- ✅ MIDI 输出:`mido` + `python-rtmidi`,默认创建虚拟端口「M60 Studio」,也可选系统 USB-MIDI 端口;通道/力度/All Notes Off。
- ✅ LED 指示:和弦音高类映射到数字行 1–= (C–B),经固件 `L midi <mask> r g b` 点亮键盘对应键;桌面预览同步。
- ✅ 内置复音合成器(QtMultimedia QAudioSink + numpy):无需外部音源,按下和弦垫直接发声;可开关与调音量,同时仍向 MIDI 端口输出。
- ✅ 物理键盘触发:数字行 1–= 与 Q–] 映射到 12 个和弦垫,按住发声、松开停止;固件 K 事件与本地按键自动去重。

### M4 · LED 小游戏(已完成 11 款)
- ✅ 打地鼠:9 洞(1 2 3 / Q W E / A S D)、3 条命、等级提速、命中/错过闪烁。
- ✅ Simon Says:4 色垫(1 2 3 4)、序列逐轮加长、LED 逐拍闪烁、按错结束。
- ✅ 反应速度:随机延迟后亮绿,记录毫秒,最佳成绩按最小值保存。
- ✅ 固件 `L leds <n> <idx> <r> <g> <b> ...` 直接点亮指定 LED(矩阵索引),`L leds 0` 快速熄灭,`L restore` 恢复原灯效;最高分存 `game_scores.json`。
- ✅ 扩充到 11 款:极速连击、节奏点击、灯阵记忆、数灯、找不同、多目标、灭灯、极速十连;游戏列表支持滚动选择。

### M5 · 番茄钟(已完成)
- ✅ 专注/休息时长与循环次数设置(`pomodoro.json`),开始/暂停/继续/重置/跳过,自动循环。
- ✅ 键盘数字行 1–= 12 段 LED 倒计时进度,呼吸渐灭,最后 10% 暖橙;空闲/结束恢复原灯效。
- ✅ 结束提醒:macOS 系统通知、提示音、键盘灯闪(可开关);完成番茄数写入按日统计并在统计页显示。

### M6 · 数字小键盘层(已完成)
- ✅ 键盘示意图拖动框选 4×4 区域,16 槽位可分配数字/运算符/Enter/Backspace/Tab/Esc。
- ✅ 固件 `StudioKeyboard.setup()` 追加 Layer 5;串口 `L numpad set/on/off/state/reload/dump` 运行时切换。
- ✅ 启动后选中键自动点亮青色背光,关闭恢复原灯效;配置写回 `CIRCUITPY/numpad.json` 并支持重启自动加载。

### M7 · 整体交互与收尾(已完成)
- ✅ 布局总览:解析固件 5 层 keymap,切换图层、点击按键查看各层动作、实时设备状态。
- ✅ 导入导出:统计、灯光预设、游戏记录、番茄钟、数字小键盘层、偏好设置一键备份/恢复。
- ✅ 偏好设置:自动连接、结束提醒开关、启动页面、设备信息、数据目录、重置所有数据。
- ✅ 打包:PyInstaller 脚本 `scripts/build_app.sh`,已生成 `dist/M60 Studio.app`。
- ✅ 固件串口读取优化:一次排空可用字节 + 完整写入长命令,长指令延迟降至 0.1–0.2s。

### 键盘诊断(2026-12-29 合入,已完成)
- ✅ 按键状态图(按下 / 已释放 / 未测试,疑似连击琥珀描边 + 角标)。
- ✅ 按键抖动诊断(阈值默认 50ms 可调 10–100ms,最近间隔列表 + 告警卡片 + 机械轴/磁轴排查建议)。
- ✅ 按键时序图(10s / 20s / 40s 窗口,多按键逻辑分析仪样式)。
- ✅ N 键无冲测试(数字行 1–0 同时按下峰值;M60 实测 6 键无冲)。
- ✅ HID 设备能力解析(IOKit 读报告描述符并解析能力;实机检出 Consumer、Transport、Audio、GUI App Controls、Application Launch)。
- ✅ 数据源复用主窗口 `DeviceLink`;纯逻辑内核与 HID 解析单元测试 34 项(`tests/`)。
- ✅ 明暗主题开关(右上角,持久化到 settings.json),全应用支持暗色 / 亮色;诊断页按键三态:按下=主色实心、已释放=实体键帽、未测试=虚线幽灵键。

## 6. 风险与待决事项

- **CircuitPython 6.0.0-alpha.1 偏老**:串口 REPL 协议、audio 等能力需实测,不行则先升固件。
- **macOS 音频环回捕获**:M2 的音频律动依赖虚拟音频设备,需调研最轻量方案。
- **NVM heatmap 数据格式**:`keyboard.heatmap` memoryview 的字节布局需读固件源码确认(NVM 偏移、按键索引映射)。
- **打包体积**:PySide6 全量 ~80MB,可考虑剔除 unused Qt 模块。
- **数据存储选型**(SQLite vs JSON):M1 动工时决定。

## 7. 开发节奏约定

- 每个里程碑先做最小可运行版本,实机连 M60 验证后再细化。
- 桌面端与键盘固件改动分开提交;固件改动沿用现有仓库同步流程(仓库↔CIRCUITPY diff 复核)。
- 视觉参数一律引用 theme.py,不散落硬编码。