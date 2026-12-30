# -*- coding: utf-8 -*-
"""M60 标准 60% 键位布局数据 —— 与设计样张 ROWS 完全一致。

Key: (x, y, w, code, main, sub, nav, style)
  x/y/w : 以 1u 键距为单位
  code  : JS KeyboardEvent.code 兼容的键码
  main  : 主刻字
  sub   : 副刻字(shift 符号,键帽左上角)
  nav   : 导航层功能角标(橙色)
  marks : 其他组合功能角标(青色,如 L1/L2/L3/L4、音量、宏)
  style : 'std' | 'small' | 'tiny' 刻字字号档
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Key:
    x: float
    y: float
    w: float
    code: str
    main: str
    sub: str = ""
    nav: str = ""
    style: str = "std"
    marks: tuple = ()


# 键帽上额外标注的组合功能(按住 Fn/导航/B 等触发)
FUNCTION_MARKS = {
    "Backquote": ("`",),
    "KeyD": ("L2",),
    "KeyB": ("L3",),
    "KeyM": ("M0",),
    "KeyP": ("Susp",),
    "Semicolon": ("RCtrl",),
    "ShiftLeft": ("L4",),
    "ShiftRight": ("L4",),
    "BracketLeft": ("Vol-",),
    "BracketRight": ("Vol+",),
    "Backslash": ("Mute",),
}
# 导航/方向角标(补全底行 Tap-key 的上下左右)
NAV_OVERRIDES = {
    "AltRight": "←",
    "MetaRight": "↓",
    "ContextMenu": "↑",
    "ControlRight": "→",
}


def _row(y, spec, start=0.0):
    keys, x = [], start
    for m, s, c, w, nav, st in spec:
        nav = NAV_OVERRIDES.get(c, nav)
        keys.append(Key(x=x, y=y, w=w, code=c, main=m, sub=s, nav=nav, style=st,
                        marks=FUNCTION_MARKS.get(c, ())))
        x += w
    return keys


ROWS = [
    # 数字行
    _row(0, [
        ("`", "~", "Backquote", 1, "", "std"), ("1", "!", "Digit1", 1, "", "std"),
        ("2", "@", "Digit2", 1, "", "std"), ("3", "#", "Digit3", 1, "", "std"),
        ("4", "$", "Digit4", 1, "", "std"), ("5", "%", "Digit5", 1, "", "std"),
        ("6", "^", "Digit6", 1, "", "std"), ("7", "&", "Digit7", 1, "", "std"),
        ("8", "*", "Digit8", 1, "", "std"), ("9", "(", "Digit9", 1, "", "std"),
        ("0", ")", "Digit0", 1, "", "std"), ("-", "_", "Minus", 1, "", "std"),
        ("=", "+", "Equal", 1, "", "std"),
        ("Backspace", "", "Backspace", 2, "", "small"),
    ]),
    # Tab 行
    _row(1, [
        ("Tab", "", "Tab", 1.5, "", "small"), ("Q", "", "KeyQ", 1, "", "std"),
        ("W", "", "KeyW", 1, "", "std"), ("E", "", "KeyE", 1, "", "std"),
        ("R", "", "KeyR", 1, "", "std"), ("T", "", "KeyT", 1, "", "std"),
        ("Y", "", "KeyY", 1, "", "std"), ("U", "", "KeyU", 1, "PgUp", "std"),
        ("I", "", "KeyI", 1, "", "std"), ("O", "", "KeyO", 1, "", "std"),
        ("P", "", "KeyP", 1, "", "std"), ("[", "{", "BracketLeft", 1, "", "std"),
        ("]", "}", "BracketRight", 1, "", "std"), ("\\", "|", "Backslash", 1.5, "", "std"),
    ]),
    # Caps 行
    _row(2, [
        ("Caps", "", "CapsLock", 1.75, "", "small"), ("A", "", "KeyA", 1, "", "std"),
        ("S", "", "KeyS", 1, "", "std"), ("D", "", "KeyD", 1, "", "std"),
        ("F", "", "KeyF", 1, "", "std"), ("G", "", "KeyG", 1, "", "std"),
        ("H", "", "KeyH", 1, "←", "std"), ("J", "", "KeyJ", 1, "↓", "std"),
        ("K", "", "KeyK", 1, "↑", "std"), ("L", "", "KeyL", 1, "→", "std"),
        (";", ":", "Semicolon", 1, "", "std"), ("'", "\"", "Quote", 1, "", "std"),
        ("Enter", "", "Enter", 2.25, "", "small"),
    ]),
    # Shift 行
    _row(3, [
        ("Shift", "", "ShiftLeft", 2.25, "", "small"), ("Z", "", "KeyZ", 1, "", "std"),
        ("X", "", "KeyX", 1, "", "std"), ("C", "", "KeyC", 1, "", "std"),
        ("V", "", "KeyV", 1, "", "std"), ("B", "", "KeyB", 1, "", "std"),
        ("N", "", "KeyN", 1, "PgDn", "std"), ("M", "", "KeyM", 1, "", "std"),
        (",", "<", "Comma", 1, "", "std"), (".", ">", "Period", 1, "", "std"),
        ("/", "?", "Slash", 1, "", "std"), ("Shift", "", "ShiftRight", 2.75, "", "small"),
    ]),
    # 空格行
    _row(4, [
        ("Ctrl", "", "ControlLeft", 1.25, "", "tiny"), ("Win", "", "MetaLeft", 1.25, "", "tiny"),
        ("Alt", "", "AltLeft", 1.25, "", "tiny"), ("", "", "Space", 6.25, "", "std"),
        ("Alt", "", "AltRight", 1.25, "", "tiny"), ("Win", "", "MetaRight", 1.25, "", "tiny"),
        ("Menu", "", "ContextMenu", 1.25, "", "tiny"), ("Ctrl", "", "ControlRight", 1.25, "", "tiny"),
    ]),
]

ALL_KEYS = [k for row in ROWS for k in row]
KEYMAP = {k.code: k for k in ALL_KEYS}

# 演示热度数据(样张 HEAT,后续替换为 NVM / 串口真实数据)
DEMO_HEAT = {
    "Space": 1, "KeyE": .93, "KeyT": .87, "KeyA": .85, "KeyO": .83, "KeyI": .81,
    "KeyN": .79, "KeyS": .77, "KeyR": .75, "KeyH": .71, "KeyL": .69, "KeyD": .64,
    "KeyC": .6, "KeyU": .58, "KeyM": .55, "KeyF": .53, "KeyW": .51, "KeyG": .49,
    "KeyY": .47, "KeyP": .45, "KeyB": .41, "KeyV": .39, "KeyK": .37, "KeyJ": .33,
    "KeyX": .25, "KeyQ": .19, "KeyZ": .15, "Enter": .72, "Backspace": .62,
    "Tab": .34, "CapsLock": .3, "ShiftLeft": .42, "ShiftRight": .4,
    "ControlLeft": .24, "ControlRight": .2, "MetaLeft": .22, "MetaRight": .18,
    "AltLeft": .28, "AltRight": .26, "ContextMenu": .1, "Semicolon": .32,
    "Quote": .26, "Comma": .36, "Period": .38, "Slash": .22, "BracketLeft": .2,
    "BracketRight": .18, "Backslash": .12, "Minus": .2, "Equal": .19,
    "Digit1": .34, "Digit2": .4, "Digit3": .36, "Digit4": .3, "Digit5": .33,
    "Digit6": .28, "Digit7": .24, "Digit8": .27, "Digit9": .22, "Digit0": .31,
    "Backquote": .08,
}