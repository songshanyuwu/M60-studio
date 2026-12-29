# -*- coding: utf-8 -*-
"""线性图标绘制:按样张 SVG 的 24×24 坐标系用 QPainter 复刻。"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen


def _pen(color, stroke):
    pen = QPen(QColor(color), stroke)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def _dots(p, points, r=0.6):
    p.setBrush(p.pen().color())
    for x, y in points:
        p.drawEllipse(QPointF(x, y), r, r)
    p.setBrush(Qt.BrushStyle.NoBrush)


def _draw(p, name: str):
    if name == "layout":
        p.drawRoundedRect(QRectF(2.5, 6, 19, 12), 2.5, 2.5)
        _dots(p, [(6, 10), (9.5, 10), (13, 10), (16.5, 10)])
        p.drawLine(QPointF(7.5, 14), QPointF(16.5, 14))
    elif name == "stats":
        p.drawLine(QPointF(4, 20), QPointF(4, 10))
        p.drawLine(QPointF(10, 20), QPointF(10, 4))
        p.drawLine(QPointF(16, 20), QPointF(16, 13))
        p.drawLine(QPointF(22, 20), QPointF(2, 20))
    elif name == "music":
        p.drawLine(QPointF(9, 18), QPointF(9, 6))
        p.drawLine(QPointF(9, 6), QPointF(19, 4))
        p.drawLine(QPointF(19, 4), QPointF(19, 16))
        p.drawEllipse(QPointF(6.5, 18), 2.5, 2.5)
        p.drawEllipse(QPointF(16.5, 16), 2.5, 2.5)
    elif name == "midi":
        for x, y1, y2 in [(4, 8, 16), (8, 5, 19), (12, 9, 15), (16, 4, 20), (20, 7, 17)]:
            p.drawLine(QPointF(x, y1), QPointF(x, y2))
    elif name == "pomodoro":
        p.drawEllipse(QPointF(12, 13), 8, 8)
        p.drawLine(QPointF(12, 9), QPointF(12, 13))
        p.drawLine(QPointF(12, 13), QPointF(14.5, 14.5))
        p.drawLine(QPointF(9, 2), QPointF(15, 2))
    elif name == "games":
        p.drawRoundedRect(QRectF(3, 8, 18, 11), 5, 5)
        _dots(p, [(7.5, 12.5), (16.5, 12.5)])
        path = QPainterPath()
        path.moveTo(9, 16.5)
        path.cubicTo(10.8, 17.7, 13.2, 17.7, 15, 16.5)
        p.drawPath(path)
    elif name == "numpad":
        p.drawRoundedRect(QRectF(4, 3, 16, 18), 3, 3)
        _dots(p, [(8, 7), (12, 7), (16, 7), (8, 11), (12, 11), (16, 11), (8, 15), (12, 15), (16, 15)])
    elif name == "import":
        p.drawLine(QPointF(12, 3), QPointF(12, 15))
        path = QPainterPath()
        path.moveTo(8, 11)
        path.lineTo(12, 15)
        path.lineTo(16, 11)
        p.drawPath(path)
        path = QPainterPath()
        path.moveTo(4, 17)
        path.lineTo(4, 19)
        path.arcTo(QRectF(4, 17, 4, 4), 180, -90)
        path.lineTo(18, 21)
        path.arcTo(QRectF(16, 17, 4, 4), 270, -90)
        path.lineTo(20, 17)
        p.drawPath(path)
    elif name == "settings":
        p.drawEllipse(QPointF(12, 12), 3, 3)
        for k in range(8):
            a = math.radians(k * 45)
            p.drawLine(
                QPointF(12 + 6.2 * math.cos(a), 12 + 6.2 * math.sin(a)),
                QPointF(12 + 8.6 * math.cos(a), 12 + 8.6 * math.sin(a)),
            )
        p.drawEllipse(QPointF(12, 12), 6.2, 6.2)
    elif name == "bolt":
        path = QPainterPath()
        path.moveTo(13, 2)
        path.lineTo(4.5, 13.5)
        path.lineTo(11, 13.5)
        path.lineTo(10, 22)
        path.lineTo(18.5, 10.5)
        path.lineTo(12, 10.5)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "shield":
        path = QPainterPath()
        path.moveTo(12, 3)
        path.lineTo(19, 6)
        path.lineTo(19, 11.5)
        path.cubicTo(19, 15.9, 16.1, 19.7, 12, 21)
        path.cubicTo(7.9, 19.7, 5, 15.9, 5, 11.5)
        path.lineTo(5, 6)
        path.closeSubpath()
        p.drawPath(path)
        path = QPainterPath()
        path.moveTo(9, 12)
        path.lineTo(11.2, 14.2)
        path.lineTo(15.2, 10)
        p.drawPath(path)
    elif name == "keyboard":
        p.drawRoundedRect(QRectF(2.5, 6, 19, 12), 2.5, 2.5)
        _dots(p, [(6, 10), (9.5, 10), (13, 10), (16.5, 10)])
        p.drawLine(QPointF(7.5, 14), QPointF(16.5, 14))
    elif name == "clock":
        p.drawEllipse(QPointF(12, 13), 8, 8)
        p.drawLine(QPointF(12, 9), QPointF(12, 13))
        p.drawLine(QPointF(12, 13), QPointF(14.5, 14.5))
        p.drawLine(QPointF(9, 2), QPointF(15, 2))


def draw_icon(p: QPainter, name: str, rect: QRectF, color, stroke: float = 1.7):
    """在 rect 内绘制 24×24 线性图标,stroke 为最终像素线宽。"""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    scale = rect.width() / 24.0
    p.translate(rect.x(), rect.y())
    p.scale(scale, scale)
    p.setPen(_pen(color, stroke / scale))
    p.setBrush(Qt.BrushStyle.NoBrush)
    _draw(p, name)
    p.restore()
