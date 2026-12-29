# -*- coding: utf-8 -*-
"""M60 固件灯效算法复刻(用于桌面预览)与灯效元数据。

算法与数组来自 driver/keyboard/model/m60.py 的 Backlight 类,保证预览与键盘一致。
"""
from __future__ import annotations

MODES = [
    (0, "off", "关闭"),
    (1, "mono", "单色"),
    (2, "gradient", "渐变"),
    (3, "spectrum", "彩虹"),
    (4, "spectrum_x", "横向流动"),
    (5, "spectrum_y", "纵向流动"),
    (6, "elapse", "按键涟漪"),
    (7, "broadcast", "中心扩散"),
    (8, "blackhole", "中心收缩"),
    (9, "pinwheel", "风车"),
    (10, "beacon", "单信标"),
    (11, "beacon2", "双信标"),
]
MODE_NAMES = {m[0]: m[2] for m in MODES}
MODE_KEYS = {m[0]: m[1] for m in MODES}
DYNAMIC_MODES = {3, 4, 5, 6, 7, 8, 9, 10, 11}

LEDS_X = (
    0, 16, 32, 48, 64, 80, 96, 112, 128, 144, 160, 176, 192, 216,
    220, 200, 184, 168, 152, 136, 120, 104, 88, 72, 56, 40, 24, 4,
    6, 27, 43, 59, 75, 91, 107, 123, 139, 155, 171, 187, 214,
    210, 180, 164, 148, 132, 116, 100, 84, 68, 52, 36, 10,
    2, 22, 42, 102, 162, 182, 202, 222,
    123, 82,
)
LEDS_Y = (
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16,
    32, 32, 32, 32, 32, 32, 32, 32, 32, 32, 32, 32, 32,
    48, 48, 48, 48, 48, 48, 48, 48, 48, 48, 48, 48,
    64, 64, 64, 64, 64, 64, 64, 64,
    64, 64,
)
ANGLE = (
    180, 178, 176, 173, 168, 160, 146, 128, 109, 96, 87, 82, 79, 76,
    69, 71, 72, 75, 79, 87, 109, 146, 168, 176, 180, 183, 184, 186,
    170, 170, 170, 170, 170, 170, 170, 64, 64, 64, 64, 64, 64,
    57, 54, 51, 46, 36, 9, 229, 213, 206, 202, 200, 198,
    203, 205, 209, 243, 40, 46, 50, 52,
    13, 225,
)
DISTANCE = (
    116, 101, 86, 71, 57, 45, 35, 32, 35, 45, 57, 71, 86, 108, 109, 89, 73,
    58, 43, 28, 17, 17, 28, 43, 58, 73, 89, 109, 106, 85, 69, 53, 37, 21, 5,
    11, 27, 43, 59, 75, 102, 99, 69, 54, 39, 25, 16, 20, 32, 46, 62, 77, 103,
    114, 95, 76, 33, 59, 76, 95, 114,
    33, 43,
)


def hsv_to_rgb(h, s, v):
    i = (h * 6) >> 8
    f = (h * 6) & 0xFF
    p = (v * (256 - s)) >> 8
    q = (v * (65536 - s * f)) >> 16
    t = (v * (65536 - s * (256 - f))) >> 16
    if i == 0:
        return (v, t, p)
    if i == 1:
        return (q, v, p)
    if i == 2:
        return (p, v, t)
    if i == 3:
        return (p, q, v)
    if i == 4:
        return (t, p, v)
    return (v, p, q)


def wheel(h):
    i = (h * 3) >> 8
    a = (h * 3) & 0xFF
    b = 255 - a
    if i == 0:
        return (b, a, 0)
    if i == 1:
        return (0, b, a)
    return (a, 0, b)


def wheel2(h, v):
    i = (h * 3) >> 8
    a = (h * 3) & 0xFF
    b = 255 - a
    a = a * v // 255
    b = b * v // 255
    if i == 0:
        return (b, a, 0)
    if i == 1:
        return (0, b, a)
    return (a, 0, b)


def hue_deg_to_byte(deg: float) -> int:
    return int(round((deg % 360.0) / 360.0 * 255.0)) & 0xFF


def hue_byte_to_deg(value: int) -> int:
    return int(round(value * 360.0 / 255.0)) % 360


def compute_frame(mode: int, hue: int, sat: int, val: int, n: int, enabled: bool = True, count: int = 61):
    """返回 61 个键位(键位顺序)的 (r,g,b),已按亮度 val 缩放。"""
    if not enabled or mode == 0:
        return [(0, 0, 0)] * count
    scale = max(0, min(255, val)) / 255.0
    out = []
    if mode == 1:
        rgb = hsv_to_rgb(hue, sat, 255)
        out = [rgb] * count
    elif mode == 2:
        for i in range(count):
            out.append(hsv_to_rgb((LEDS_Y[i] + hue) & 0xFF, sat, 255))
    elif mode == 3:
        rgb = wheel(n)
        out = [rgb] * count
    elif mode == 4:
        for i in range(count):
            out.append(wheel((LEDS_X[i] + n) & 0xFF))
    elif mode == 5:
        for i in range(count):
            out.append(wheel((LEDS_Y[i] + n) & 0xFF))
    elif mode == 6:
        for i in range(count):
            t = (n * 3 + i * 11) & 0xFF
            if t < 160:
                out.append(wheel2(255 - t, t))
            else:
                out.append((0, 0, 0))
    elif mode == 7:
        for i in range(count):
            out.append(wheel((DISTANCE[i] - n) & 0xFF))
    elif mode == 8:
        for i in range(count):
            out.append(wheel2((DISTANCE[i] + n) & 0xFF, max(0, DISTANCE[i] * 2 - 10)))
    elif mode == 9:
        for i in range(count):
            out.append(wheel((ANGLE[i] + n) & 0xFF))
    elif mode == 10:
        for i in range(count):
            offset = (ANGLE[i] + n) & 0xFF
            if offset < 64:
                offset <<= 2
            else:
                offset = 0
            out.append(wheel(offset))
    elif mode == 11:
        for i in range(count):
            offset = (ANGLE[i] + n) & 0xFF
            if offset < 64:
                offset <<= 2
            elif 128 < offset < 192:
                offset = (offset - 128) << 2
            else:
                offset = 0
            out.append(wheel(offset))
    else:
        out = [(0, 0, 0)] * count
    return [(int(r * scale), int(g * scale), int(b * scale)) for r, g, b in out]
