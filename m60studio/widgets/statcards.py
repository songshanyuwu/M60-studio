# -*- coding: utf-8 -*-
"""顶部 4 张指标卡 —— 样张 .stat 的 QPainter 复刻。"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from .. import theme
from .common import font, rounded_path
from .icons import draw_icon

def _accent_colors(kind: str):
    if kind == "violet":
        return (QColor(167, 139, 250, 31), QColor(167, 139, 250, 61), QColor(theme.ACCENT2))
    if kind == "warm":
        return (QColor(255, 107, 69, 26), QColor(255, 107, 69, 56), QColor(theme.WARM_TEXT))
    return (theme.accent_alpha(26), theme.accent_alpha(46), QColor(theme.ACCENT))

SPARK_POINTS = [(0, 27), (10, 22), (20, 25), (30, 16), (40, 19), (50, 11), (60, 14), (70, 8), (86, 5)]


class StatCard(QWidget):
    """label: 标题;value: [(文本, 'big'|'small')];foot: [(文本, 颜色, 是否加粗)]。"""

    def __init__(self, label, value, foot, icon, accent="cyan", spark=False, parent=None):
        super().__init__(parent)
        self._label = label
        self._value = list(value)
        self._foot = list(foot)
        self._icon = icon
        self._accent_kind = accent if accent in ("cyan", "violet", "warm") else "cyan"
        self._spark = spark
        self.setFixedHeight(102)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_value(self, value):
        self._value = list(value)
        self.update()

    def set_foot(self, foot):
        self._foot = list(foot)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w, h = self.width(), self.height()
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = rounded_path(r, 16)
        g = QLinearGradient(0, 0, 0, h)
        if theme.is_light():
            g.setColorAt(0.0, QColor(255, 255, 255, 242))
            g.setColorAt(1.0, QColor(255, 255, 255, 200))
            p.fillPath(path, QBrush(g))
            p.setPen(QPen(QColor(15, 23, 42, 26), 1))
            p.drawPath(path)
        else:
            g.setColorAt(0.0, theme.soft(13))
            g.setColorAt(1.0, theme.soft(5))
            p.fillPath(path, QBrush(g))
            p.setPen(QPen(theme.soft(19), 1))
            p.drawPath(path)

            # 顶部高光线
            hl = QLinearGradient(0, 0, w, 0)
            hl.setColorAt(0.0, theme.soft(0))
            hl.setColorAt(0.5, theme.soft(56))
            hl.setColorAt(1.0, theme.soft(0))
            p.setPen(QPen(QBrush(hl), 1))
            p.drawLine(QPointF(1, 0.5), QPointF(w - 1, 0.5))

        # 标题
        p.setFont(font(11.5))
        p.setPen(QColor(theme.MUTED))
        p.drawText(QPointF(16, 15 + 12), self._label)

        # 图标盒
        box = QRectF(w - 16 - 26, 15, 26, 26)
        bg, border, icon_color = _accent_colors(self._accent_kind)
        p.setPen(QPen(border, 1))
        p.setBrush(bg)
        p.drawRoundedRect(box, 8, 8)
        draw_icon(p, self._icon, box.adjusted(6, 6, -6, -6), icon_color, 1.8)

        # 主数值
        big = font(27, QFont.Weight.DemiBold, spacing=-0.6)
        small = font(11.5, QFont.Weight.Medium)
        big_fm = QFontMetricsF(big)
        small_fm = QFontMetricsF(small)
        baseline = 15 + 12 + 6 + big_fm.ascent()
        x = 16.0
        for text, kind in self._value:
            if kind == "small":
                p.setFont(small)
                p.setPen(QColor(theme.MUTED))
                p.drawText(QPointF(x, baseline - 1), text)
                x += small_fm.horizontalAdvance(text) + 3
            else:
                p.setFont(big)
                p.setPen(QColor(theme.TEXT))
                p.drawText(QPointF(x, baseline), text)
                x += big_fm.horizontalAdvance(text) + 4

        # 脚注
        p.setFont(font(11))
        fm = p.fontMetrics()
        fx = 16.0
        fy = baseline + 7 + fm.ascent()
        for text, color, bold in self._foot:
            token = theme.token_of(color)
            if token:
                color = getattr(theme, token)
            f = font(11, QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
            p.setFont(f)
            p.setPen(QColor(color))
            p.drawText(QPointF(fx, fy), text)
            fx += QFontMetricsF(f).horizontalAdvance(text)

        if self._spark:
            self._paint_spark(p, w, h)

    def _paint_spark(self, p: QPainter, w: int, h: int):
        ox, oy = w - 12 - 86, h - 8 - 34
        p.save()
        p.translate(ox, oy)
        p.setOpacity(0.85)
        line = QPainterPath()
        for i, (x, y) in enumerate(SPARK_POINTS):
            if i == 0:
                line.moveTo(x, y)
            else:
                line.lineTo(x, y)
        fill = QPainterPath(line)
        fill.lineTo(86, 34)
        fill.lineTo(0, 34)
        fill.closeSubpath()
        g = QLinearGradient(0, 0, 0, 34)
        g.setColorAt(0.0, theme.accent_alpha(89))
        g.setColorAt(1.0, theme.accent_alpha(0))
        p.fillPath(fill, QBrush(g))
        pen = QPen(QColor(theme.ACCENT), 1.6)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(line)
        p.restore()
