# -*- coding: utf-8 -*-
"""按键时序图:多按键逻辑分析仪式时间线,窗口 10s / 20s / 40s。

水平方向为时间(0s 在最右),每条泳道是一个按键:
释放时处于上方水平线,按下时下降到下方水平线;被打断的未松开段以圆点收尾。
泳道数量不设上限,画布随泳道数向下延伸,容器固定高度并在右侧提供纵向滚动条。
"""
from typing import List

from PySide6.QtCore import QPointF, QRectF, QSize, Signal, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel,
                               QPushButton, QScrollArea, QSizePolicy, QVBoxLayout,
                               QWidget)

from m60studio import theme
from m60studio.core.diagnostics import TimingLane

SPAN_OPTIONS = (10000.0, 20000.0, 40000.0)

LANE_HEIGHT = 28.0
AXIS_HEIGHT = 22.0
TOP_PAD = 4.0
BOTTOM_PAD = 6.0
LEFT_PAD = 64.0
RIGHT_PAD = 14.0
MIN_CANVAS_HEIGHT = 190
SCROLL_VIEWPORT_HEIGHT = 190


def lane_color(index: int) -> QColor:
    hue = (index * 137.508 + 45.0) % 360.0
    return QColor.fromHsvF(hue / 360.0, 0.55, 0.98)


class _TimingCanvas(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._lanes: List[TimingLane] = []
        self._now_ms = 0.0
        self._window_ms = 20000.0
        self.setMinimumHeight(MIN_CANVAS_HEIGHT)
        self.setFixedHeight(MIN_CANVAS_HEIGHT)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def sizeHint(self) -> QSize:
        return QSize(640, self.height())

    def content_height(self, lane_count: int) -> int:
        if lane_count <= 0:
            return MIN_CANVAS_HEIGHT
        need = TOP_PAD + AXIS_HEIGHT + 4.0 + lane_count * LANE_HEIGHT + BOTTOM_PAD
        return max(MIN_CANVAS_HEIGHT, int(need + 0.999))

    def set_data(self, now_ms: float, lanes: List[TimingLane], window_ms: float) -> None:
        self._now_ms = now_ms
        self._lanes = list(lanes)
        self._window_ms = window_ms
        target_h = self.content_height(len(self._lanes))
        if self.height() != target_h or self.minimumHeight() != target_h:
            self.setFixedHeight(target_h)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        left, right = LEFT_PAD, RIGHT_PAD
        plot_w = w - left - right
        lanes_top = TOP_PAD + AXIS_HEIGHT + 4.0
        plot_h = h - lanes_top - BOTTOM_PAD
        if plot_w <= 10 or plot_h <= 10:
            painter.end()
            return

        now = self._now_ms
        window = self._window_ms
        start = now - window

        # 网格与时间刻度(顶部固定时间轴,泳道全部向下延伸)
        grid_pen = QPen(theme.soft(18), 1.0)
        tick_font = QFont()
        tick_font.setPixelSize(10)
        painter.setFont(tick_font)
        for k in range(6):
            x = left + plot_w * k / 5.0
            painter.setPen(grid_pen)
            painter.drawLine(QPointF(x, lanes_top), QPointF(x, lanes_top + plot_h))
            painter.setPen(QColor(theme.MUTED))
            seconds = (k - 5) * window / 5000.0
            label = f"{seconds:g} s"
            painter.drawText(QRectF(x - 36, TOP_PAD, 72, AXIS_HEIGHT),
                             Qt.AlignHCenter | Qt.AlignVCenter, label)

        lanes = self._lanes
        if not lanes:
            empty_font = QFont()
            empty_font.setPixelSize(12)
            painter.setFont(empty_font)
            painter.setPen(QColor(theme.MUTED))
            painter.drawText(QRectF(left, lanes_top, plot_w, plot_h),
                             Qt.AlignCenter, "按下任意键开始")
            painter.end()
            return

        label_font = QFont()
        label_font.setPixelSize(11)
        label_font.setBold(False)

        def to_x(t: float) -> float:
            ratio = (t - start) / window if window > 0 else 0.0
            ratio = max(0.0, min(1.0, ratio))
            return left + ratio * plot_w

        # 全部按键泳道都绘制,不截断;画布高度随泳道数增长,由外层滚动区承载
        for idx, lane in enumerate(lanes):
            color = lane_color(idx)
            row_top = lanes_top + idx * LANE_HEIGHT
            y_released = row_top + LANE_HEIGHT * 0.30
            y_pressed = row_top + LANE_HEIGHT * 0.72

            painter.setFont(label_font)
            painter.setPen(color)
            fm = QFontMetrics(label_font)
            label = fm.elidedText(lane.key, Qt.ElideRight, int(left - 12))
            painter.drawText(QRectF(4, row_top, left - 12, LANE_HEIGHT),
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
        self.title_label = QLabel("按键时序图")
        self.title_label.setObjectName("cardTitle")
        self.title_label.setAccessibleName("按键时序图")
        self._hint = QLabel("下降：按下 · 上升：释放")
        self._hint.setProperty("role", "muted")
        header.addWidget(self.title_label)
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
        close_btn.setToolTip("关闭按键时序图")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self.closed.emit)
        header.addSpacing(4)
        header.addWidget(close_btn)

        layout.addLayout(header)

        # 固定可视高度;泳道数据超出时在右侧自动显示纵向滚动条
        self.scroll = QScrollArea(self)
        self.scroll.setObjectName("timingScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll.setFixedHeight(SCROLL_VIEWPORT_HEIGHT)
        self.canvas = _TimingCanvas(self)
        self.scroll.setWidget(self.canvas)
        layout.addWidget(self.scroll)

    @property
    def window_ms(self) -> float:
        return self._window_ms

    def _set_window(self, ms: float) -> None:
        self._window_ms = ms
        self._hint.setText(f"下降：按下 · 上升：释放 · 最近 {int(ms / 1000)} 秒")

    def set_lanes(self, now_ms: float, lanes: List[TimingLane]) -> None:
        self.canvas.set_data(now_ms, lanes, self._window_ms)
