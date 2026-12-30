# -*- coding: utf-8 -*-
"""分时击键速度柱状图 + 高频按键 TOP 5 —— 样张 .bars / .topkeys 的 QPainter 复刻。"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from .. import theme
from .common import font, rounded_path

HOURS = [2, 0, 0, 0, 0, 0, 4, 18, 46, 72, 88, 76, 95, 64, 118, 104, 92, 86, 70, 58, 44, 30, 12, 4]
NOW_HOUR = 14
AXIS_LABELS = ["00", "04", "08", "12", "16", "20", "24"]
TOP_KEYS = [("E", 100, "1,204"), ("空格", 88, "1,061"), ("T", 74, "892"), ("A", 66, "798"), ("O", 58, "701")]


class SpeedBars(QWidget):
    """24 小时击键速度柱状图,当前时段橙色高亮并带圆点。"""

    def __init__(self, hours=None, now_hour=NOW_HOUR, parent=None):
        super().__init__(parent)
        self._hours = list(hours if hours is not None else HOURS)
        self._now = now_hour
        self.setMinimumHeight(120)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_data(self, hours, now_hour=None):
        self._hours = list(hours)
        if now_hour is not None:
            self._now = now_hour
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        axis_h = 20
        top_pad = 10
        chart_h = max(20, h - axis_h - top_pad)
        n = len(self._hours)
        slot = w / float(n)
        gap = 4.0
        bar_w = max(2.0, slot - gap)
        peak = max(1, max(self._hours))
        base_y = top_pad + chart_h

        for i, v in enumerate(self._hours):
            bh = max(3.0, v / float(peak) * chart_h)
            x = i * slot + gap * 0.5
            y = base_y - bh
            rect = QRectF(x, y, bar_w, bh)
            hot = i == self._now
            path = QPainterPath()
            r = min(4.0, bar_w / 2.0)
            path.addRoundedRect(rect, r, r)
            g = QLinearGradient(0, y, 0, base_y)
            if hot:
                g.setColorAt(0.0, QColor("#ff8a5c"))
                g.setColorAt(0.55, QColor(theme.WARM))
                g.setColorAt(1.0, QColor(255, 107, 69, 56))
                p.setOpacity(1.0)
                # 外发光
                for expand, alpha in ((4, 18), (2, 30)):
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor(255, 107, 69, alpha))
                    p.drawRoundedRect(rect.adjusted(-expand, -expand, expand, expand), r + expand, r + expand)
            else:
                g.setColorAt(0.0, theme.accent_alpha(242))
                g.setColorAt(1.0, theme.accent_alpha(56))
                p.setOpacity(0.22 if i > self._now else 0.78)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(g))
            p.drawPath(path)
            if hot:
                dot = QPointF(rect.center().x(), y - 7)
                p.setOpacity(1.0)
                p.setBrush(QColor(255, 107, 69, 110))
                p.drawEllipse(dot, 6, 6)
                p.setBrush(QColor(theme.WARM_TEXT))
                p.drawEllipse(dot, 2.5, 2.5)

        # 空数据占位提示
        if not any(self._hours):
            p.setOpacity(1.0)
            p.setFont(font(11))
            p.setPen(QColor(theme.MUTED2))
            p.drawText(QRectF(0, top_pad, w, chart_h), Qt.AlignmentFlag.AlignCenter, "该时间段暂无击键记录")

        # 时间轴
        p.setOpacity(1.0)
        p.setFont(font(10, mono=True))
        p.setPen(QColor(theme.MUTED))
        fm = QFontMetricsF(p.font())
        ay = base_y + 8 + fm.ascent()
        for i, label in enumerate(AXIS_LABELS):
            x = i / float(len(AXIS_LABELS) - 1) * w
            tw = fm.horizontalAdvance(label)
            if i == 0:
                p.drawText(QPointF(0, ay), label)
            elif i == len(AXIS_LABELS) - 1:
                p.drawText(QPointF(w - tw, ay), label)
            else:
                p.drawText(QPointF(x - tw / 2, ay), label)


class TopKeys(QWidget):
    """高频按键 TOP 5 列表,左侧带 1px 分隔线。"""

    def __init__(self, items=None, parent=None):
        super().__init__(parent)
        self._items = list(items if items is not None else TOP_KEYS)
        self.setFixedWidth(178)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)

    def set_items(self, items):
        self._items = list(items)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        p.setPen(QPen(theme.soft(19), 1))
        p.drawLine(QPointF(0.5, 0), QPointF(0.5, h))

        p.setFont(font(11, QFont.Weight.Medium, spacing=0.4))
        p.setPen(QColor(theme.MUTED))
        p.drawText(QPointF(14, 12), "高频按键 TOP 5")

        if not self._items:
            p.setFont(font(11))
            p.setPen(QColor(theme.MUTED2))
            p.drawText(QRectF(14, 26, w - 14, max(20, h - 26)), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, "暂无按键记录")
            return

        y = 24.0
        row_h = 23.0
        badge_font = font(10.5, QFont.Weight.DemiBold, mono=True)
        badge_fm = QFontMetricsF(badge_font)
        for label, pct, count in self._items:
            bw = max(24.0, badge_fm.horizontalAdvance(label) + 10.0)
            badge = QRectF(14, y, bw, 18)
            p.setPen(QPen(theme.soft(19), 1))
            p.setBrush(theme.soft(14))
            p.drawRoundedRect(badge, 5, 5)
            p.setFont(badge_font)
            p.setPen(QColor(theme.STRONG))
            p.drawText(badge, Qt.AlignmentFlag.AlignCenter, label)

            track_x = 14 + bw + 8
            track = QRectF(track_x, y + 6.5, max(10, w - track_x - 42), 5)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(theme.soft(18))
            p.drawRoundedRect(track, 2.5, 2.5)
            fill = QRectF(track.x(), track.y(), track.width() * pct / 100.0, track.height())
            g = QLinearGradient(fill.left(), 0, fill.right(), 0)
            g.setColorAt(0.0, QColor(theme.ACCENT))
            g.setColorAt(1.0, QColor(theme.ACCENT2))
            p.setBrush(QBrush(g))
            p.drawRoundedRect(fill, 2.5, 2.5)

            p.setFont(font(10.5))
            p.setPen(QColor(theme.MUTED))
            p.drawText(QRectF(w - 40, y, 40, 18), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, count)
            y += row_h

