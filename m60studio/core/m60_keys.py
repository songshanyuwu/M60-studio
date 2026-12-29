# -*- coding: utf-8 -*-
"""M60 物理键位映射。

固件串口回传的 ``K <index> <0|1>`` 中 index 是矩阵扫描索引(0-60),
不是键帽位置顺序。这里按固件驱动 ``model/m60.py`` 的 COORDS / KEY_NAME 还原:

    物理位置 pos → 矩阵索引 COORDS[pos] → 固件键名 KEY_NAME[pos]

键帽几何直接复用 ``keyboard_layout.ROWS`` (同为 60% 15u 布局)。
"""
from dataclasses import dataclass
from typing import Dict, List

from m60studio.keyboard_layout import ROWS

# 与固件 driver/keyboard/model/m60.py 保持一致
KEY_NAME = (
    "ESC", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "-", "=", "BACKSPACE",
    "TAB", "Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P", "[", "]", "|",
    "CAPS", "A", "S", "D", "F", "G", "H", "J", "K", "L", ";", '"', "ENTER",
    "LSHIFT", "Z", "X", "C", "V", "B", "N", "M", ",", ".", "/", "RSHIFT",
    "LCTRL", "LGUI", "LALT", "SPACE", "RALT", "MENU", "FN", "RCTRL",
)

COORDS = (
    0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13,
    27, 26, 25, 24, 23, 22, 21, 20, 19, 18, 17, 16, 15, 14,
    28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40,
    52, 51, 50, 49, 48, 47, 46, 45, 44, 43, 42, 41,
    53, 54, 55, 56, 57, 58, 59, 60,
)

DISPLAY_NAME = {
    "ESC": "Esc",
    "BACKSPACE": "Backspace",
    "TAB": "Tab",
    "CAPS": "Caps",
    "ENTER": "Enter",
    "LSHIFT": "LShift",
    "RSHIFT": "RShift",
    "LCTRL": "LCtrl",
    "RCTRL": "RCtrl",
    "LGUI": "LGui",
    "LALT": "LAlt",
    "SPACE": "Space",
    "RALT": "RAlt",
    "MENU": "Menu",
    "FN": "Fn",
    "|": "\\",
}

# N 键无冲测试目标:主键区数字行 1-0
NKRO_TARGETS = tuple("1234567890")


@dataclass(frozen=True)
class Key:
    pos: int           # 物理位置(固件 COORDS 下标)
    matrix_index: int  # 矩阵扫描索引(串口 K 事件里的 index)
    label: str         # 固件键名
    display: str       # 界面展示名
    x: float           # 1u 为单位
    y: float
    w: float


def _build_keys() -> List[Key]:
    geometry = [k for row in ROWS for k in row]
    assert len(geometry) == len(KEY_NAME) == len(COORDS) == 61
    keys = []
    for pos, (geo, label, idx) in enumerate(zip(geometry, KEY_NAME, COORDS)):
        keys.append(Key(
            pos=pos,
            matrix_index=idx,
            label=label,
            display=DISPLAY_NAME.get(label, label),
            x=geo.x,
            y=geo.y,
            w=geo.w,
        ))
    return keys


KEYS: List[Key] = _build_keys()
BY_MATRIX: Dict[int, Key] = {k.matrix_index: k for k in KEYS}
BY_LABEL: Dict[str, Key] = {k.label: k for k in KEYS}
BY_DISPLAY: Dict[str, Key] = {k.display: k for k in KEYS}
