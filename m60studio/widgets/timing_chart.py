# -*- coding: utf-8 -*-
"""按键时序图:多按键逻辑分析仪式时间线,窗口 10s / 20s / 40s。

水平方向为时间(0s 在最右),每条泳道是一个按键:
释放时处于上方水平线,按下时下降到下方水平线;被打断的未松开段以圆点收尾。
"""
from typing import List

from PySide6.QtCore import QPointF, QRectF, Signal, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel,
                               QPushButton, QSizePolicy, QVBoxLayout, QWidget)

from m60studio import theme
from m60studio.core.diagnostics import TimingLane

SPAN_OPTIONS = (10000.0, 20000.0, 40000.0)


def lane_color(index: int) -> QColor:
    hue = (index * 137.508 + 45.0) % 360.0
    return QColor.fromHsvF(hue / 360.0, 0.55, 0.98)


class _TimingCanvas(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._lanes: List[TimingLane] = []
        self._now_ms = 0.0
        self._window_ms = 20000.0
        self.setMinimumHeight(190)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_data(self, now_ms: float, lanes: List[TimingLane], window_ms: float) -> None:
        self._now_ms = now_ms
        self._lanes = lanes
        self._window_ms = window_ms
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        left, right, top, bottom = 64.0, 14.0, 8.0, 24.0
        plot_w = w - left - right
        plot_h = h - top - bottom
        if plot_w <= 10 or plot_h <= 10:
            painter.end()
            return

        now = self._now_ms
        window = self._window_ms
        start = now - window

        # 网格与时间刻度
        grid_pen = QPen(theme.soft(18), 1.0)
        tick_font = QFont()
        tick_font.setPixelSize(10)
        painter.setFont(tick_font)
        for k in range(6):
            x = left + plot_w * k / 5.0
            painter.setPen(grid_pen)
            painter.drawLine(QPointF(x, top), QPointF(x, top + plot_h))
            painter.setPen(QColor(theme.MUTED))
            seconds = (k - 5) * window / 5000.0
            label = f"{seconds:g} s"
            painter.drawText(QRectF(x - 36, top + plot_h + 4, 72, 16),
                             Qt.AlignHCenter | Qt.AlignTop, label)

        lanes = self._lanes
        if not lanes:
            empty_font = QFont()
            empty_font.setPixelSize(12)
            painter.setFont(empty_font)
            painter.setPen(QColor(theme.MUTED))
            painter.drawText(QRectF(left, top, plot_w, plot_h),
                             Qt.AlignCenter, "按下任意键开始")
            painter.end()
            return

        max_rows = max(1, int(plot_h // 26))
        max_rows = min(max_rows, 10)
        shown = lanes
        if len(lanes) > max_rows:
            # 优先显示最近有活动的按键,保持原有先后顺序
            ranked = sorted(range(len(lanes)), key=lambda i: max(
                (r.end_ms if r.end_ms is not None else r.start_ms) for r in lanes[i].rows
            ), reverse=True)[:max_rows]
            keep = set(sorted(ranked))
            shown = [lane for i, lane in enumerate(lanes) if i in keep]

        row_h = min(34.0, plot_h / max(1, len(shown)))
        label_font = QFont()
        label_font.setPixelSize(11)
        label_font.setBold(False)

        def to_x(t: float) -> float:
            ratio = (t - start) / window if window > 0 else 0.0
            ratio = max(0.0, min(1.0, ratio))
            return left + ratio * plot_w

        for idx, lane in enumerate(shown):
            color = lane_color(idx)
            row_top = top + idx * row_h
            y_released = row_top + max(5.0, row_h * 0.24)
            y_pressed = row_top + row_h - max(5.0, row_h * 0.24)
            if y_pressed - y_released < 6:
                y_pressed = y_released + 6

            painter.setFont(label_font)
            painter.setPen(color)
            fm = QFontMetrics(label_font)
            label = fm.elidedText(lane.key, Qt.ElideRight, int(left - 12))
            painter.drawText(QRectF(4, y_released - 8, left - 12, 18),
                             Qt.AlignRight | Qt.AlignVCenter, label)

            path = QPainterPath()
            path.moveTo(left, y_released)
            cur_y = y_released
            for row in lane.rows:
                if row.start_ms >= start:
                    x = to_x(row.start_ms)
                    path.lineTo(x, cur_y)
                    path.lineTo(x, y_pressed)
                    cur_y = y_pressed
                else:
                    # 窗口开始时该段已经按下
                    path.moveTo(left, y_pressed)
                    cur_y = y_pressed
                end = row.end_ms
                if end is None or end > now:
                    path.lineTo(left + plot_w, cur_y)
                else:
                    x = to_x(end)
                    path.lineTo(x, y_pressed)
                    path.lineTo(x, y_released)
                    cur_y = y_released
            path.lineTo(left + plot_w, cur_y)

            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(color, 1.6))
            painter.drawPath(path)

            for row in lane.rows:
                if (row.end_ms is not None and row.interrupted
                        and row.end_ms >= start):
                    painter.setPen(Qt.NoPen)
                    painter.setBrush(color)
                    painter.drawEllipse(QPointF(to_x(row.end_ms), y_pressed), 3.0, 3.0)

        painter.end()


class TimingChartPanel(QFrame):
    closed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self._window_ms = 20000.0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 14, 12)
        layout.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(10)
        title = QLabel("按键时序图")
        title.setObjectName("cardTitle")
        self._hint = QLabel("下降：按下 · 上升：释放")
        self._hint.setProperty("role", "muted")
        header.addWidget(title)
        header.addSpacing(6)
        header.addWidget(self._hint)
        header.addStretch(1)

        self._span_group = QButtonGroup(self)
        self._span_group.setExclusive(True)
        for ms in SPAN_OPTIONS:
            btn = QPushButton(f"{int(ms / 1000)}s")
            btn.setCheckable(True)
            btn.setProperty("role", "span")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setChecked(ms == self._window_ms)
            btn.clicked.connect(lambda checked=False, v=ms: self._set_window(v))
            self._span_group.addButton(btn)
            header.addWidget(btn)

        close_btn = QPushButton("✕")
        close_btn.setProperty("role", "close")
        close_btn.setToolTip("关闭按键时序")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self.closed.emit)
        header.addSpacing(4)
        header.addWidget(close_btn)

        layout.addLayout(header)
        self.canvas = _TimingCanvas(self)
        layout.addWidget(self.canvas, 1)

    @property
    def window_ms(self) -> float:
        return self._window_ms

    def _set_window(self, ms: float) -> None:
        self._window_ms = ms
        self._hint.setText(f"下降：按下 · 上升：释放 · 最近 {int(ms / 1000)} 秒")

    def set_lanes(self, now_ms: float, lanes: List[TimingLane]) -> None:
        self.canvas.set_data(now_ms, lanes, self._window_ms)
