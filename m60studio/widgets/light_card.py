# -*- coding: utf-8 -*-
"""灯光与音乐卡片 —— 样张 .light-card 的 QPainter 复刻(界面交互版,设备下发在 M2)。"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetricsF,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QGridLayout,
    QHBoxLayout,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import theme
from .common import Card, Chip, LinkLabel, TinyButton, font, make_label, rounded_path
from .icons import draw_icon

PRESETS = [
    ("关闭", 0), ("单色", 1), ("渐变", 2), ("彩虹", 3),
    ("横向流动", 4), ("纵向流动", 5), ("按键涟漪", 6), ("中心扩散", 7),
    ("中心收缩", 8), ("风车", 9), ("单信标", 10), ("双信标", 11),
]

SWATCH_COLORS = ["#5ce1e6", "#a78bfa", "#ff6b45", "#34d399", "#f472b6", "#fbbf24"]


def _linear(rect: QRectF, stops, angle_deg: float = 90.0) -> QLinearGradient:
    """CSS linear-gradient 近似:angle 90 = 从左到右,180 = 从上到下。"""
    rad = math.radians(angle_deg)
    dx, dy = math.sin(rad), -math.cos(rad)
    cx, cy = rect.center().x(), rect.center().y()
    half = (abs(dx) * rect.width() + abs(dy) * rect.height()) / 2.0
    g = QLinearGradient(cx - dx * half, cy - dy * half, cx + dx * half, cy + dy * half)
    for pos, color in stops:
        g.setColorAt(pos, QColor(color))
    return g


def _radial(rect: QRectF, fx: float, fy: float, stops, radius_factor: float = 1.0) -> QRadialGradient:
    center = QPointF(rect.x() + fx * rect.width(), rect.y() + fy * rect.height())
    radius = max(rect.width(), rect.height()) * radius_factor
    g = QRadialGradient(center, radius)
    for pos, color in stops:
        g.setColorAt(pos, QColor(color))
    return g


def paint_swatch(p: QPainter, rect: QRectF, mode: int):
    """绘制 12 种固件灯效(0-11)的色块示意。"""
    p.save()
    path = rounded_path(rect, 6)
    p.setClipPath(path)
    p.fillRect(rect, QColor("#0b0f18"))
    if mode == 1:
        p.fillRect(rect, QBrush(_linear(rect, [(0, "#0e7490"), (0.5, "#67e8f9"), (1, "#0e7490")], 90)))
    elif mode == 2:
        p.fillRect(rect, QBrush(_linear(rect, [(0, "#1d4ed8"), (0.5, "#38bdf8"), (1, "#1d4ed8")], 180)))
    elif mode == 3:
        p.fillRect(rect, QBrush(_linear(rect, [(0, "#ef4444"), (0.25, "#f59e0b"), (0.5, "#22c55e"),
                                               (0.75, "#3b82f6"), (1, "#a855f7")], 90)))
    elif mode == 4:
        p.fillRect(rect, QBrush(_linear(rect, [(0, "#ef4444"), (0.25, "#f59e0b"), (0.5, "#22c55e"),
                                               (0.75, "#3b82f6"), (1, "#a855f7")], 90)))
        p.fillRect(rect, QBrush(_radial(rect, 0.5, 0.5, [(0, QColor(255, 255, 255, 150)),
                                                         (0.35, QColor(255, 255, 255, 0))], 0.6)))
    elif mode == 5:
        p.fillRect(rect, QBrush(_linear(rect, [(0, "#ef4444"), (0.25, "#f59e0b"), (0.5, "#22c55e"),
                                               (0.75, "#3b82f6"), (1, "#a855f7")], 180)))
    elif mode == 6:
        p.fillRect(rect, QBrush(_radial(rect, 0.55, 0.55, [(0, "#f0abfc"), (0.6, "#6d28d9"), (1, "#1e1b4b")], 0.9)))
    elif mode == 7:
        p.fillRect(rect, QColor("#0c4a6e"))
        p.fillRect(rect, QBrush(_radial(rect, 0.5, 0.5, [(0, "#ffffff"), (0.3, "#38bdf8"),
                                                         (0.7, "#1e3a8a"), (1, "#0c4a6e")], 0.75)))
    elif mode == 8:
        p.fillRect(rect, QColor("#38bdf8"))
        p.fillRect(rect, QBrush(_radial(rect, 0.5, 0.5, [(0, "#0f172a"), (0.55, "#1e3a8a"),
                                                         (1, QColor(56, 189, 248, 0))], 0.75)))
    elif mode == 9:
        p.fillRect(rect, QColor("#1e1b4b"))
        p.fillRect(rect, QBrush(_radial(rect, 0.30, 0.40, [(0, "#c4b5fd"), (0.45, QColor(196, 181, 253, 0))], 0.7)))
        p.fillRect(rect, QBrush(_radial(rect, 0.75, 0.65, [(0, "#f9a8d4"), (0.40, QColor(249, 168, 212, 0))], 0.65)))
    elif mode == 10:
        p.fillRect(rect, QBrush(_linear(rect, [(0, "#0c4a6e"), (1, "#1e3a8a")], 90)))
        p.fillRect(rect, QBrush(_radial(rect, 0.25, 0.5, [(0, "#ffffff"), (0.18, "#a5f3fc"),
                                                          (0.4, QColor(165, 243, 252, 0))], 0.75)))
    elif mode == 11:
        p.fillRect(rect, QBrush(_linear(rect, [(0, "#1e1b4b"), (1, "#0f172a")], 180)))
        p.fillRect(rect, QBrush(_radial(rect, 0.25, 0.5, [(0, "#ffffff"), (0.18, "#a5f3fc"),
                                                          (0.4, QColor(165, 243, 252, 0))], 0.6)))
        p.fillRect(rect, QBrush(_radial(rect, 0.75, 0.5, [(0, "#ffffff"), (0.18, "#a5f3fc"),
                                                          (0.4, QColor(165, 243, 252, 0))], 0.6)))
    p.restore()
    p.setPen(QPen(QColor(255, 255, 255, 26), 1))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)


class PresetButton(QAbstractButton):
    def __init__(self, name: str, index: int, parent=None):
        super().__init__(parent)
        self._name = name
        self._index = index
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(46)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        on = self.isChecked()
        hover = self.underMouse()
        if on:
            p.setPen(QPen(theme.accent_alpha(153), 1))
            p.setBrush(theme.accent_alpha(23))
        else:
            p.setPen(QPen(theme.soft(46 if hover else 19), 1))
            p.setBrush(theme.soft(8))
        p.drawRoundedRect(r, 10, 10)
        paint_swatch(p, QRectF(6, 5, w - 12, 22), self._index)
        f = font(10.5, QFont.Weight.Medium if on else QFont.Weight.Normal, spacing=0.3)
        p.setFont(f)
        fm = QFontMetricsF(f)
        tw = fm.horizontalAdvance(self._name)
        dot_w = 9.0 if on else 0.0
        x = (w - tw - dot_w) / 2.0
        p.setPen(QColor(theme.STRONG) if on else QColor(theme.SECONDARY))
        p.drawText(QPointF(x, 31 + fm.ascent()), self._name)
        if on:
            p.setFont(font(8))
            p.setPen(QColor(theme.ACCENT))
            p.drawText(QPointF(x + tw + 2, 31 + fm.ascent() - 1), "●")


class ColorSwatch(QAbstractButton):
    def __init__(self, color: str, parent=None):
        super().__init__(parent)
        self._color = color
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(24, 24)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        c = QPointF(12, 12)
        if self.isChecked():
            p.setPen(QPen(QColor("#ffffff" if theme.is_light() else "#0c1018"), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(c, 9.6, 9.6)
            p.setPen(QPen(QColor(theme.ACCENT), 1.5))
            p.drawEllipse(c, 11.2, 11.2)
        p.setPen(QPen(theme.soft(56), 1.5))
        p.setBrush(QColor(self._color))
        p.drawEllipse(c, 8, 8)


class GradientSlider(QWidget):
    valueChanged = Signal(int)

    def __init__(self, minimum: int, maximum: int, value: int, kind: str = "fill",
                 accent: str = "#5ce1e6", parent=None):
        super().__init__(parent)
        self._min = minimum
        self._max = maximum
        self._value = value
        self._kind = kind
        self._accent = accent
        self.setFixedHeight(20)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def value(self) -> int:
        return self._value

    def set_value(self, v: int):
        v = max(self._min, min(self._max, int(v)))
        if v != self._value:
            self._value = v
            self.update()
            self.valueChanged.emit(v)

    def _ratio(self) -> float:
        return (self._value - self._min) / float(max(1, self._max - self._min))

    def _set_from_x(self, x: float):
        w = self.width()
        ratio = (x - 6.5) / max(1.0, w - 13.0)
        ratio = max(0.0, min(1.0, ratio))
        self.set_value(round(self._min + ratio * (self._max - self._min)))

    def mousePressEvent(self, event):
        self._set_from_x(event.position().x())

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            self._set_from_x(event.position().x())

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        cy = h / 2.0
        track = QRectF(0, cy - 2, w, 4)
        p.setPen(Qt.PenStyle.NoPen)
        if self._kind == "hue":
            g = _linear(track, [(0, "#f87171"), (1 / 6, "#fbbf24"), (2 / 6, "#4ade80"), (3 / 6, "#22d3ee"),
                                (4 / 6, "#818cf8"), (5 / 6, "#f472b6"), (1, "#f87171")], 90)
            p.setBrush(QBrush(g))
            p.drawRoundedRect(track, 2, 2)
        else:
            p.setBrush(theme.soft(31))
            p.drawRoundedRect(track, 2, 2)
            fill_w = track.width() * self._ratio()
            if fill_w > 0.5:
                p.setBrush(QColor(self._accent))
                p.drawRoundedRect(QRectF(track.x(), track.y(), fill_w, track.height()), 2, 2)
        tx = 6.5 + self._ratio() * (w - 13.0)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 70) if not theme.is_light() else QColor(15, 23, 42, 42))
        p.drawEllipse(QPointF(tx, cy + 1.5), 8.0, 8.0)
        p.setBrush(theme.accent_alpha(56))
        p.drawEllipse(QPointF(tx, cy), 9.5, 9.5)
        p.setPen(QPen(QColor(0, 0, 0, 77) if not theme.is_light() else QColor(15, 23, 42, 80), 1))
        p.setBrush(QColor(theme.STRONG))
        p.drawEllipse(QPointF(tx, cy), 6.5, 6.5)


class EqBars(QWidget):
    """样张 .eq:7 根跳动的均衡器柱。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(70)
        self._timer.timeout.connect(self._tick)
        self.setFixedSize(44, 26)

    def _tick(self):
        self._phase += 0.18
        self.update()

    def showEvent(self, event):
        self._timer.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        n = 7
        bw = 3.0
        gap = 2.5
        total = n * bw + (n - 1) * gap
        x0 = (self.width() - total) / 2.0
        base = self.height()
        speeds = [1.0, 1.35, 0.85, 1.5, 1.1, 1.25, 0.9]
        for i in range(n):
            v = 0.5 + 0.5 * math.sin(self._phase * speeds[i] + i * 0.9)
            bh = 26 * (0.18 + 0.78 * v)
            rect = QRectF(x0 + i * (bw + gap), base - bh, bw, bh)
            g = QLinearGradient(0, rect.top(), 0, rect.bottom())
            g.setColorAt(0.0, QColor("#7ff3f5"))
            g.setColorAt(1.0, QColor("#a78bfa"))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(g))
            p.drawRoundedRect(rect, 1.5, 1.5)


class AlbumArt(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(46, 46)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(0, 0, 46, 46)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(79, 143, 247, 70))
        p.drawRoundedRect(rect.adjusted(-2, 1, 2, 4), 14, 14)
        path = rounded_path(rect, 12)
        p.save()
        p.setClipPath(path)
        p.fillRect(rect, QBrush(_radial(rect, 0.30, 0.25, [(0, "#7ff3f5"), (0.4, "#4f8ff7"),
                                                           (0.78, "#7c3aed"), (1, "#2e1065")], 0.85)))
        p.fillRect(rect, QBrush(_radial(rect, 0.70, 0.78, [(0, QColor(255, 182, 72, 217)),
                                                           (0.46, QColor(255, 182, 72, 0))], 0.6)))
        p.restore()
        p.setPen(QPen(QColor(255, 255, 255, 102), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)
        draw_icon(p, "music", QRectF(13, 13, 20, 20), QColor("#ffffff"), 1.8)


class LightCard(Card):
    preset_changed = Signal(int)
    brightness_changed = Signal(int)
    speed_changed = Signal(int)
    hue_changed = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # 头部
        head = QWidget()
        hl = QHBoxLayout(head)
        hl.setContentsMargins(18, 14, 18, 0)
        hl.setSpacing(12)
        titles = QVBoxLayout()
        titles.setSpacing(3)
        titles.addWidget(make_label("灯光与音乐", 14, QFont.Weight.DemiBold, spacing=0.2))
        titles.addWidget(make_label("灯效随节奏与任务联动", 11, QFont.Weight.Normal, theme.MUTED))
        hl.addLayout(titles)
        hl.addStretch(1)
        hl.addWidget(Chip('<span style="color:#5ce1e6">●</span> <b style="color:#eafcff">VU 呼吸</b> 运行中'))
        root.addWidget(head)

        # 曲目行
        track = QWidget()
        tl = QHBoxLayout(track)
        tl.setContentsMargins(18, 12, 18, 10)
        tl.setSpacing(12)
        tl.addWidget(AlbumArt())
        info = QVBoxLayout()
        info.setSpacing(3)
        info.addWidget(make_label("Weightless", 13, QFont.Weight.DemiBold, spacing=0.2))
        info.addWidget(make_label("Marconi Union · 音乐律动", 11, QFont.Weight.Normal, theme.MUTED))
        tl.addLayout(info)
        tl.addStretch(1)
        tl.addWidget(EqBars())
        root.addWidget(track)

        # 12 种灯效预设
        grid_wrap = QWidget()
        gl = QGridLayout(grid_wrap)
        gl.setContentsMargins(18, 2, 18, 4)
        gl.setHorizontalSpacing(8)
        gl.setVerticalSpacing(6)
        self._preset_group = QButtonGroup(self)
        self._preset_group.setExclusive(True)
        for i, (name, _) in enumerate(PRESETS):
            btn = PresetButton(name, i)
            self._preset_group.addButton(btn, i)
            gl.addWidget(btn, i // 4, i % 4)
            if i == 0:
                btn.setChecked(True)
        self._preset_group.idClicked.connect(self.preset_changed.emit)
        root.addWidget(grid_wrap)

        # 主色
        sw_wrap = QWidget()
        sl = QHBoxLayout(sw_wrap)
        sl.setContentsMargins(18, 6, 18, 0)
        sl.setSpacing(7)
        sl.addWidget(make_label("主色", 11, QFont.Weight.Normal, theme.MUTED))
        sl.addSpacing(2)
        self._color_group = QButtonGroup(self)
        self._color_group.setExclusive(True)
        for i, color in enumerate(SWATCH_COLORS):
            sw = ColorSwatch(color)
            self._color_group.addButton(sw, i)
            sl.addWidget(sw)
            if i == 0:
                sw.setChecked(True)
        sl.addStretch(1)
        root.addWidget(sw_wrap)

        # 滑块
        self._brightness = self._add_slider(root, "亮度", 10, 100, 72, "fill", "#5ce1e6", "%")
        self._speed = self._add_slider(root, "速度", 10, 100, 40, "fill", "#a78bfa", "x")
        self._hue = self._add_slider(root, "色相", 0, 360, 186, "hue", "#5ce1e6", "°")
        self._syncing = False
        self._brightness.valueChanged.connect(self._emit_brightness)
        self._speed.valueChanged.connect(self._emit_speed)
        self._hue.valueChanged.connect(self._emit_hue)

        # 底部操作
        foot = QWidget()
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(18, 10, 18, 14)
        fl.addWidget(TinyButton("保存为我的预设"))
        fl.addStretch(1)
        fl.addWidget(LinkLabel("同步到键盘 →"))
        root.addWidget(foot)

    def _add_slider(self, root, label, minimum, maximum, value, kind, accent, unit):
        row = QWidget()
        rl = QHBoxLayout(row)
        rl.setContentsMargins(18, 6, 18, 0)
        rl.setSpacing(10)
        lbl = make_label(label, 11.5, QFont.Weight.Normal, "#9aa5b8")
        lbl.setFixedWidth(44)
        rl.addWidget(lbl)
        slider = GradientSlider(minimum, maximum, value, kind, accent)
        rl.addWidget(slider, 1)
        out = make_label("", 10.5, QFont.Weight.Normal, "#c6cfdf", mono=True)
        out.setFixedWidth(46)
        out.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        rl.addWidget(out)

        def fmt(v):
            if unit == "%":
                return "%d%%" % v
            if unit == "x":
                return "%.1fx" % (v / 100.0 * 1.4)
            return "%d°" % v

        out.setText(fmt(value))
        slider.valueChanged.connect(lambda v: out.setText(fmt(v)))
        root.addWidget(row)
        return slider

    def _emit_brightness(self, value: int):
        if not self._syncing:
            self.brightness_changed.emit(value)

    def _emit_speed(self, value: int):
        if not self._syncing:
            self.speed_changed.emit(value)

    def _emit_hue(self, value: int):
        if not self._syncing:
            self.hue_changed.emit(value)

    def brightness(self) -> int:
        return self._brightness.value()

    def set_state(self, mode: int, val: int, hue: int, sat: int = 255):
        """同步设备状态到卡片控件(不触发信号)。"""
        self._syncing = True
        try:
            btn = self._preset_group.button(int(mode))
            if btn is not None:
                btn.setChecked(True)
            self._brightness.set_value(int(round(val / 255.0 * 100)))
            self._hue.set_value(int(round(hue * 360.0 / 255.0)) % 360)
        finally:
            self._syncing = False
