# -*- coding: utf-8 -*-
"""M60 Studio 视觉主题 —— 参数照搬设计样张 m60-companion-preview.html

支持暗色 / 亮色两套色板:set_mode("dark" | "light") 会就地更新本模块的色板常量,
并通知订阅者(标签、样式、自绘控件)刷新。
"""
from __future__ import annotations

import re

from PySide6.QtGui import QColor

# ---------- 暗色色板(默认)----------
_DARK = {
    # 全局
    "BG": "#07090d",
    "PANEL": "rgba(255,255,255,.038)",
    "PANEL_STRONG": "rgba(255,255,255,.06)",
    "LINE": "rgba(255,255,255,.075)",
    "TEXT": "#eef2f8",
    "MUTED": "#7c8699",
    "ACCENT": "#5ce1e6",
    "ACCENT2": "#a78bfa",
    "WARM": "#ff6b45",
    "GREEN": "#34d399",
    "WARN": "#ffb547",
    # 窗口底渐变 / 氛围光
    "WIN_BG_TOP": "#14171f",
    "WIN_BG_BOTTOM": "#0b0d13",
    "AMBIENT": [
        (12, -10, 500, "#38bdf8", 0.16),
        (96, 8, 460, "#a78bfa", 0.16),
        (55, 115, 500, "#ff6b45", 0.10),
    ],
    # 键帽
    "KEY_BG_TOP": "#232938",
    "KEY_BG_MID": "#181d29",
    "KEY_BG_BOTTOM": "#12161f",
    "KEY_BORDER": "rgba(255,255,255,.085)",
    "KEY_EXTRUSION": "#04060a",
    "KEY_SHADOW": (0, 0, 0, 127),
    "KEY_INNER_TOP": (255, 255, 255, 36),
    "KEY_GLINT": (255, 255, 255, 26),
    "PRESSED_GLOW": (92, 225, 230, 89),
    "RGB_KEY_BG_TOP": "#1d2434",
    "RGB_KEY_BG_MID": "#141a27",
    "RGB_KEY_BG_BOTTOM": "#0d121c",
    # 语义补充色
    "BASE_BG": "#10141c",       # 输入框 / 弹层底
    "DIALOG_BG": "#12161f",
    "STRONG": "#eafcff",        # 高强调文字 / 激活图标
    "SECONDARY": "#98a2b5",     # 次级文字
    "MUTED2": "#6d788c",
    "DIM": "#5d6779",           # 分组标题 / 弱化
    "SOFT_TEXT": "#c6cfdf",
    "FAINT": "#4f5869",
    "WARM_TEXT": "#ffb39d",
    "MINT": "#7ee8c0",
    "ON_ACCENT": "#061014",     # 青色主按钮上的文字
    "ROLL_HOVER": "rgba(255,255,255,.28)",
    "SIDEBAR_BG": "rgba(0,0,0,.22)",
    "ACCENT_HOVER": "#7eeaf0",
    "ACCENT_PRESSED": "#3fc7cd",
    "MENU_BG": "#10141c",
}

# ---------- 亮色色板 ----------
_LIGHT = {
    "BG": "#eef2f8",
    "PANEL": "rgba(255,255,255,.78)",
    "PANEL_STRONG": "rgba(255,255,255,.94)",
    "LINE": "rgba(15,23,42,.10)",
    "TEXT": "#111c2e",
    "MUTED": "#5b677c",
    "ACCENT": "#0e7490",
    "ACCENT2": "#6d28d9",
    "WARM": "#d9481c",
    "GREEN": "#059669",
    "WARN": "#b45309",
    "WIN_BG_TOP": "#f8fafd",
    "WIN_BG_BOTTOM": "#e6ecf5",
    "AMBIENT": [
        (12, -10, 500, "#7dd3fc", 0.20),
        (96, 8, 460, "#c4b5fd", 0.20),
        (55, 115, 500, "#fdba74", 0.14),
    ],
    "KEY_BG_TOP": "#ffffff",
    "KEY_BG_MID": "#f3f6fb",
    "KEY_BG_BOTTOM": "#e6edf6",
    "KEY_BORDER": "rgba(15,23,42,.14)",
    "KEY_EXTRUSION": "#c2cedd",
    "KEY_SHADOW": (15, 23, 42, 46),
    "KEY_INNER_TOP": (255, 255, 255, 230),
    "KEY_GLINT": (255, 255, 255, 140),
    "PRESSED_GLOW": (14, 116, 144, 70),
    "RGB_KEY_BG_TOP": "#ffffff",
    "RGB_KEY_BG_MID": "#f5f8fd",
    "RGB_KEY_BG_BOTTOM": "#e8eef8",
    "BASE_BG": "#ffffff",
    "DIALOG_BG": "#f7f9fd",
    "STRONG": "#0f172a",
    "SECONDARY": "#475569",
    "MUTED2": "#64748b",
    "DIM": "#8a95a8",
    "SOFT_TEXT": "#334155",
    "FAINT": "#94a3b8",
    "WARM_TEXT": "#b93d17",
    "MINT": "#047857",
    "ON_ACCENT": "#ffffff",
    "ROLL_HOVER": "rgba(15,23,42,.24)",
    "SIDEBAR_BG": "rgba(15,23,42,.035)",
    "ACCENT_HOVER": "#0b647c",
    "ACCENT_PRESSED": "#0a586e",
    "MENU_BG": "#ffffff",
}

MODE = "dark"

# ---------- 静态参数 ----------
RADIUS = 18                  # 卡片圆角 px

# 键帽参数
KEY_RADIUS = 10
PRESSED_OFFSET_Y = 3
PRESSED_BRIGHTNESS = 1.3

# 热度叠层透明度公式(样张 --op: 0.08 + heat*0.9)
TINT_OP_BASE = 0.08
TINT_OP_SLOPE = 0.9

# 热度色板(样张 STOPS)
HEAT_STOPS = [
    (0.00, (0x1b, 0x24, 0x36)),
    (0.22, (0x1b, 0x4f, 0x9c)),
    (0.42, (0x1a, 0xa6, 0xc9)),
    (0.58, (0x38, 0xd3, 0x9f)),
    (0.74, (0xc8, 0xe0, 0x63)),
    (0.88, (0xff, 0xb5, 0x47)),
    (1.00, (0xff, 0x5a, 0x36)),
]

# RGB 背光色相公式
RGB_HUE_BASE = 196
RGB_HUE_X_STEP = 17
RGB_HUE_Y_STEP = 46

# 字体
FONT_FAMILIES = ["SF Pro Display", "PingFang SC", "Helvetica Neue"]
MONO_FAMILIES = ["SF Mono", "Menlo", "Monaco"]

# 旧暗色字面量 → 语义 token(用于刷新既有标签的颜色)
_TOKEN_ALIASES = {
    "#eef2f8": "TEXT",
    "#eafcff": "STRONG",
    "#7c8699": "MUTED",
    "#7b8698": "MUTED",
    "#6d788c": "MUTED2",
    "#6f7a8e": "MUTED2",
    "#5d6779": "DIM",
    "#98a2b5": "SECONDARY",
    "#9aa5b8": "SECONDARY",
    "#8e99ad": "SECONDARY",
    "#c6cfdf": "SOFT_TEXT",
    "#b7c1d4": "SOFT_TEXT",
    "#c2cbdb": "SOFT_TEXT",
    "#aab4c6": "SOFT_TEXT",
    "#4f5869": "FAINT",
    "#5ce1e6": "ACCENT",
    "#7eeaf0": "ACCENT",
    "#b9f3f6": "ACCENT",
    "#7dd3fc": "ACCENT",
    "#a78bfa": "ACCENT2",
    "#ff6b45": "WARM",
    "#ffb39d": "WARM_TEXT",
    "#34d399": "GREEN",
    "#7ee8c0": "MINT",
    "#5ee0b0": "MINT",
    "#ffb547": "WARN",
    "#061014": "ON_ACCENT",
}

_subscribers = []

# 应用当前模式
for _k, _v in _DARK.items():
    globals()[_k] = _v


def is_light() -> bool:
    return MODE == "light"


def subscribe(callback) -> None:
    """注册主题切换回调(重复注册会被忽略)。"""
    if callback not in _subscribers:
        _subscribers.append(callback)


def unsubscribe(callback) -> None:
    if callback in _subscribers:
        _subscribers.remove(callback)


def set_mode(mode: str) -> None:
    """切换色板:dark / light,并通知所有订阅者刷新。"""
    global MODE
    mode = "light" if mode == "light" else "dark"
    if mode == MODE:
        return
    MODE = mode
    palette = _LIGHT if mode == "light" else _DARK
    for key, value in palette.items():
        globals()[key] = value
    for cb in list(_subscribers):
        try:
            cb()
        except RuntimeError:
            # 控件已被销毁
            unsubscribe(cb)


def token_of(color_spec) -> str:
    """把旧的暗色字面量或当前 token 值映射成语义 token 名;未识别返回空串。"""
    if not isinstance(color_spec, str):
        return ""
    key = color_spec.strip().lower()
    if key in _TOKEN_ALIASES:
        return _TOKEN_ALIASES[key]
    for token in ("TEXT", "MUTED", "MUTED2", "DIM", "SECONDARY", "STRONG",
                  "SOFT_TEXT", "FAINT", "ACCENT", "ACCENT2", "WARM",
                  "WARM_TEXT", "GREEN", "MINT", "WARN", "ON_ACCENT"):
        if key == _DARK.get(token, "").lower() or key == _LIGHT.get(token, "").lower():
            return token
    return ""


def themed_html(html: str) -> str:
    """把富文本里内联的旧暗色 hex 替换为当前主题 token 色。"""
    if not isinstance(html, str) or "#" not in html:
        return html

    def repl(match):
        token = token_of(match.group(0))
        return globals()[token] if token else match.group(0)

    return re.sub(r"#[0-9a-fA-F]{6}", repl, html)


def soft(alpha: int) -> QColor:
    """半透明前景色(描边 / 浅底 / 高光):暗色为白 alpha,亮色为墨色 alpha。"""
    if MODE == "light":
        a = min(255, int(alpha * 1.25 + 6))
        return QColor(15, 23, 42, a)
    return QColor(255, 255, 255, int(alpha))


def accent_alpha(alpha: int) -> QColor:
    """半透明主色(描边 / 发光 / 选中底)。"""
    if MODE == "light":
        return QColor(14, 116, 144, int(alpha))
    return QColor(92, 225, 230, int(alpha))


def well(alpha: int) -> QColor:
    """凹陷底色(分段控件外框 / 轨道槽)。"""
    if MODE == "light":
        return QColor(15, 23, 42, max(6, int(alpha * 0.30)))
    return QColor(0, 0, 0, int(alpha))


def heat_color(t: float):
    """热度 0~1 → (r,g,b),样张 heatColor() 的逐段线性插值。"""
    t = max(0.0, min(1.0, t))
    for i in range(len(HEAT_STOPS) - 1):
        a, ca = HEAT_STOPS[i]
        b, cb = HEAT_STOPS[i + 1]
        if a <= t <= b:
            k = (t - a) / (b - a)
            return tuple(round(ca[j] * (1 - k) + cb[j] * k) for j in range(3))
    return HEAT_STOPS[-1][1]
