# -*- coding: utf-8 -*-
"""M60 60% 键盘绘制组件(诊断页用)。

三种状态在明暗主题下都清晰可辨:
  按下   —— 主色实心键帽 + 发光 + 下沉
  已释放 —— 凸起实体键帽(按过)
  未测试 —— 透明 + 虚线轮廓(幽灵键)
疑似连击的键帽带琥珀色描边与计数角标,悬停显示统计,点击发出 key_clicked 信号。
"""
from typing import Dict, Optional, Set

from PySide6.QtCore import QPointF, QRectF, Signal, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetrics, QLinearGradient,
                           QPainter, QPen)
from PySide6.QtWidgets import QToolTip, QWidget

from m60studio import theme
from m60studio.core.diagnostics import KeyChatterStat
from m60studio.core.m60_keys import KEYS
from m60studio.widgets.common import register_restyler


def _fmt_interval(stat: KeyChatterStat) -> str:
    if stat.count <= 1 or stat.min_interval_ms == stat.max_interval_ms:
        return f"{stat.min_interval_ms:.1f} ms"
    return f"{stat.min_interval_ms:.1f} ms – {stat.max_interval_ms:.1f} ms"


class DiagKeyboard(QWidget):
    key_clicked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pressed: Set[str] = set()
        self._seen: Set[str] = set()
        self._stats: Dict[str, KeyChatterStat] = {}
        self._threshold_ms = 50.0
        self._show_chatter = True
        self._rects: Dict[str, QRectF] = {}
        self._hover_key: Optional[str] = None
        self.setMouseTracking(True)
        self.setMinimumHeight(230)
        self.setSizePolicy(self.sizePolicy().horizontalPolicy(),
                           self.sizePolicy().verticalPolicy())
        register_restyler(self, lambda w: w.update())

    # ---------- 对外状态接口 ----------
    def set_pressed(self, keys: Set[str]) -> None:
        self._pressed = set(keys)
        self.update()

    def set_seen(self, keys: Set[str]) -> None:
        self._seen = set(keys)
        self.update()

    def set_chatter_stats(self, stats: Dict[str, KeyChatterStat],
                          threshold_ms: float) -> None:
        self._stats = dict(stats)
        self._threshold_ms = threshold_ms
        self.update()

    def set_show_chatter(self, show: bool) -> None:
        self._show_chatter = show
        self.update()

    def reset_states(self) -> None:
        self._pressed.clear()
        self._seen.clear()
        self._stats.clear()
        self._hover_key = None
        self.update()

    @property
    def pressed_keys(self) -> Set[str]:
        return set(self._pressed)

    @property
    def seen_keys(self) -> Set[str]:
        return set(self._seen)

    # ---------- 几何 ----------
    def _layout_keys(self, width: int, height: int) -> None:
        pad_x, pad_y = 10.0, 8.0
        unit = min((width - 2 * pad_x) / 15.0, (height - 2 * pad_y) / 5.0)
        unit = max(unit, 8.0)
        gap = max(3.0, unit * 0.11)
        total_w, total_h = unit * 15.0, unit * 5.0
        ox = (width - total_w) / 2.0
        oy = (height - total_h) / 2.0
        self._rects = {}
        for key in KEYS:
            rect = QRectF(
                ox + key.x * unit + gap / 2.0,
                oy + key.y * unit + gap / 2.0,
                key.w * unit - gap,
                unit - gap,
            )
            self._rects[key.display] = rect

    def _key_at(self, pos: QPointF) -> Optional[str]:
        for display, rect in self._rects.items():
            if rect.contains(pos):
                return display
        return None

    def resizeEvent(self, event) -> None:
        self._layout_keys(self.width(), self.height())
        super().resizeEvent(event)

    # ---------- 绘制 ----------
    def paintEvent(self, event) -> None:
        if not self._rects:
            self._layout_keys(self.width(), self.height())
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        light = theme.is_light()
        unit = (self._rects.get("1").height() + 3) if "1" in self._rects else 40.0

        for key in KEYS:
            rect = self._rects.get(key.display)
            if rect is None:
                continue
            display = key.display
            pressed = display in self._pressed
            seen = display in self._seen or pressed
            stat = self._stats.get(display)
            chatter = self._show_chatter and stat is not None and stat.count > 0

            cap = rect.translated(0, theme.PRESSED_OFFSET_Y if pressed else 0.0)
            radius = min(theme.KEY_RADIUS, max(4.0, cap.height() * 0.22))

            if not seen:
                # 未测试:透明幽灵键 + 虚线描边,与"已释放"的实体键帽明显区分
                fill = QColor(255, 255, 255, 8) if not light else QColor(255, 255, 255, 90)
                painter.setPen(Qt.NoPen)
                painter.setBrush(fill)
                painter.drawRoundedRect(cap, radius, radius)
                ghost_pen = QPen(theme.soft(34) if not light else QColor(15, 23, 42, 58), 1.0)
                ghost_pen.setStyle(Qt.PenStyle.DashLine)
                ghost_pen.setDashPattern([3.0, 3.0])
                painter.setPen(ghost_pen)
                painter.setBrush(Qt.NoBrush)
                painter.drawRoundedRect(cap, radius, radius)
            else:
                # 键帽厚度投影(未测试键没有厚度)
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(theme.KEY_EXTRUSION))
                painter.drawRoundedRect(rect.translated(0, 4), radius, radius)

                gradient = QLinearGradient(cap.topLeft(), cap.bottomLeft())
                if pressed:
                    if light:
                        gradient.setColorAt(0.0, QColor("#127f96"))
                        gradient.setColorAt(0.55, QColor("#0e7490"))
                        gradient.setColorAt(1.0, QColor("#0a5f78"))
                    else:
                        top = QColor(theme.KEY_BG_TOP).lighter(165)
                        mid = QColor(theme.KEY_BG_MID).lighter(160)
                        bottom = QColor(theme.KEY_BG_BOTTOM).lighter(150)
                        gradient.setColorAt(0.0, top)
                        gradient.setColorAt(0.55, mid)
                        gradient.setColorAt(1.0, bottom)
                else:
                    gradient.setColorAt(0.0, QColor(theme.KEY_BG_TOP))
                    gradient.setColorAt(0.55, QColor(theme.KEY_BG_MID))
                    gradient.setColorAt(1.0, QColor(theme.KEY_BG_BOTTOM))

                if pressed:
                    painter.setPen(QPen(theme.accent_alpha(70), 5))
                    painter.setBrush(Qt.NoBrush)
                    painter.drawRoundedRect(cap.adjusted(-0.5, -0.5, 0.5, 0.5), radius, radius)
                    border = QPen(theme.accent_alpha(200), 1.5)
                elif chatter:
                    border = QPen(QColor("#f59e0b"), 2.0)
                else:
                    border = QPen(QColor(15, 23, 42, 72) if light else theme.soft(36), 1.0)

                painter.setBrush(QBrush(gradient))
                painter.setPen(border)
                painter.drawRoundedRect(cap, radius, radius)

                if chatter and not pressed:
                    painter.setPen(Qt.NoPen)
                    painter.setBrush(QColor(245, 158, 11, 34 if light else 26))
                    painter.drawRoundedRect(cap.adjusted(1, 1, -1, -1), radius - 1, radius - 1)

                # 顶部内高光
                painter.setPen(QPen(QColor(255, 255, 255, 200 if light else 30), 1.0))
                painter.drawLine(QPointF(cap.left() + radius, cap.top() + 1.2),
                                 QPointF(cap.right() - radius, cap.top() + 1.2))

            # 刻字
            label = display
            if len(label) == 1:
                px = max(8, min(16, int(unit * 0.30)))
            elif len(label) <= 3:
                px = max(8, min(14, int(unit * 0.23)))
            elif len(label) <= 5:
                px = max(8, min(12, int(unit * 0.19)))
            else:
                px = max(7, min(11, int(unit * 0.17)))
            font = QFont()
            font.setPixelSize(px)
            font.setBold(len(label) == 1)
            painter.setFont(font)
            if pressed:
                text_color = QColor("#ffffff")
            elif seen:
                text_color = QColor(theme.TEXT)
            else:
                text_color = QColor(theme.MUTED)
                text_color.setAlpha(150 if not light else 165)
            painter.setPen(text_color)
            fm = QFontMetrics(font)
            text = fm.elidedText(label, Qt.ElideRight, int(cap.width() - 6))
            painter.drawText(cap.adjusted(2, 0, -2, 0), Qt.AlignCenter, text)

            # 连击计数角标
            if chatter:
                r = max(6.5, min(9.0, unit * 0.15))
                cx = cap.right() - r - 1.5
                cy = cap.top() + r + 1.5
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor("#f59e0b"))
                painter.drawEllipse(QPointF(cx, cy), r, r)
                badge_font = QFont()
                badge_font.setPixelSize(max(8, int(r * 1.45)))
                badge_font.setBold(True)
                painter.setFont(badge_font)
                painter.setPen(QColor("#1a1305"))
                badge_text = str(stat.count) if stat.count <= 9 else "9+"
                painter.drawText(QRectF(cx - r, cy - r, 2 * r, 2 * r),
                                 Qt.AlignCenter, badge_text)

        painter.end()

    # ---------- 鼠标交互 ----------
    def _tooltip_html(self, display: str) -> str:
        stat = self._stats.get(display)
        if stat is None or stat.count <= 0:
            return ""
        return (
            f"<b>{display}</b> · 疑似按键连击<br>"
            f"检测到抖动/总共按键次数：{stat.count}/{stat.presses}<br>"
            f"连击间隔时间：{_fmt_interval(stat)}<br>"
            f"连击时间阈值：&lt; {self._threshold_ms:.0f} ms<br>"
            f"<span style='color:{theme.MUTED}'>点击查看详情</span>"
        )

    def mouseMoveEvent(self, event) -> None:
        key = self._key_at(event.position())
        if key != self._hover_key:
            self._hover_key = key
            if key and self._show_chatter and self._tooltip_html(key):
                self.setCursor(Qt.PointingHandCursor)
                QToolTip.showText(event.globalPosition().toPoint(),
                                  self._tooltip_html(key), self)
            else:
                self.unsetCursor()
                QToolTip.hideText()
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            key = self._key_at(event.position())
            if key:
                self.key_clicked.emit(key)
        super().mousePressEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover_key = None
        QToolTip.hideText()
        self.unsetCursor()
        super().leaveEvent(event)
