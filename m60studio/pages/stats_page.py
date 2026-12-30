# -*- coding: utf-8 -*-
"""打字统计页(M1):指标卡 + 键盘热力图 + 分时速度 + 灯光卡 + 实时状态。

数据来源:
  - 本地敲击:TypingMeter 实时 WPM/专注计时,StatsStore 按日 JSON 存档
  - 键盘累计:NVM 热力图经串口 raw REPL 拉取(「从键盘同步」按钮)
  - 无任何真实数据时展示样张演示数据,首次敲击或同步后自动切换为真实数据
"""
from __future__ import annotations

import datetime
import time

from PySide6.QtCore import QDate, QPointF, QRectF, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import theme
from ..core import device as device_mod
from ..core.light import hue_deg_to_byte
from ..core.settings import SettingsStore
from ..core.sounds import TYPING_SOUNDS, TypingSoundPlayer
from ..core.stats import MATRIX_TO_CODE, StatsStore, TypingMeter, key_label, normalize_heat
from ..keyboard_layout import DEMO_HEAT
from ..widgets.bars import HOURS, NOW_HOUR, TOP_KEYS, SpeedBars, TopKeys
from ..widgets.common import (Avatar, Card, Chip, SegmentedControl, TinyButton, font,
                              make_label, style_combo, style_dialog, style_scroll,
                              style_soft_accent_button)
from ..widgets.keyboard import KeyboardWidget
from ..widgets.light_card import LightCard
from ..widgets.statcards import StatCard

WEEKDAYS = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]
MODIFIER_CODES = {
    "MetaLeft", "MetaRight", "AltLeft", "AltRight", "ControlLeft", "ControlRight",
}


class LegendScale(QWidget):
    """低频 → 高频 热度色带。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._dimmed = False
        self.setFixedSize(232, 16)

    def set_dimmed(self, dimmed: bool):
        self._dimmed = dimmed
        self.update()

    def paintEvent(self, event):
        if self._dimmed:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setFont(font(11))
        p.setPen(QColor(theme.MUTED))
        p.drawText(QPointF(0, 12), "低频")
        bar = QRectF(38, 5, 150, 6)
        g = QLinearGradient(bar.left(), 0, bar.right(), 0)
        for pos, rgb in theme.HEAT_STOPS:
            g.setColorAt(pos, QColor(*rgb))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(g))
        p.drawRoundedRect(bar, 3, 3)
        p.setPen(QColor(theme.MUTED))
        p.drawText(QPointF(bar.right() + 9, 12), "高频")


class HintLabel(QWidget):
    """样张 .kb-hint:按键提示。"""

    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        self._text = text
        self.setFixedHeight(20)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def sizeHint(self):
        fm = QFontMetricsF(font(11))
        return QSize(int(29 + fm.horizontalAdvance(self._text)), 20)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        box = QRectF(0, 2, 22, 16)
        p.setPen(QPen(theme.soft(19), 1))
        p.setBrush(theme.soft(15))
        p.drawRoundedRect(box, 5, 5)
        p.setFont(font(10.5))
        p.setPen(QColor(theme.SOFT_TEXT))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, "⌨")
        p.setFont(font(11))
        p.setPen(QColor(theme.MUTED2))
        fm = QFontMetricsF(p.font())
        p.drawText(QPointF(29, 2 + 16 / 2.0 + fm.ascent() / 2.0 - 1), self._text)


class StatusGrid(QWidget):
    """样张 .status-grid:2×2 状态格。"""

    def __init__(self, cells, parent=None):
        super().__init__(parent)
        self._cells = list(cells)
        self.setFixedHeight(100)

    def set_cells(self, cells):
        self._cells = list(cells)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        outer = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.soft(19))
        p.drawRoundedRect(outer, 12, 12)
        cw = (w - 1) / 2.0
        ch = (h - 1) / 2.0
        for i, (k, v, em) in enumerate(self._cells[:4]):
            col, row = i % 2, i // 2
            cell = QRectF(col * (cw + 1), row * (ch + 1), cw, ch)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.BASE_BG))
            p.drawRect(cell)
            p.setFont(font(10.5))
            p.setPen(QColor(theme.MUTED))
            p.drawText(QPointF(cell.x() + 13, cell.y() + 11 + 10), k)
            p.setFont(font(12.5, QFont.Weight.DemiBold))
            p.setPen(QColor(theme.TEXT))
            fm = QFontMetricsF(p.font())
            vy = cell.y() + 11 + 10 + 4 + fm.ascent()
            p.drawText(QPointF(cell.x() + 13, vy), v)
            if em:
                vw = fm.horizontalAdvance(v)
                ef = font(10, QFont.Weight.Medium)
                efm = QFontMetricsF(ef)
                ew = efm.horizontalAdvance(em) + 12
                pill = QRectF(cell.x() + 13 + vw + 6, vy - efm.ascent() - 2, ew, efm.height() + 1)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(52, 211, 153, 31))
                p.drawRoundedRect(pill, pill.height() / 2, pill.height() / 2)
                p.setFont(ef)
                p.setPen(QColor(theme.MINT))
                p.drawText(pill, Qt.AlignmentFlag.AlignCenter, em)


class StatusCard(Card):
    def __init__(self, parent=None):
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        head = QWidget()
        hl = QVBoxLayout(head)
        hl.setContentsMargins(18, 16, 18, 0)
        hl.setSpacing(4)
        hl.addWidget(make_label("实时状态", 14, QFont.Weight.DemiBold, spacing=0.2))
        hl.addWidget(make_label("来自 M60 的当前运行参数", 11, QFont.Weight.Normal, theme.MUTED))
        root.addWidget(head)
        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(16, 12, 16, 12)
        self.grid = StatusGrid([
            ("当前模式", "普通输入", "可切换"),
            ("当前层", "普通输入", ""),
            ("LED 背光", "64 颗 · 72%", ""),
            ("连接状态", "USB-C", "稳定"),
        ])
        wl.addWidget(self.grid)
        root.addWidget(wrap)


class SyncWorker(QThread):
    succeeded = Signal(dict)
    failed = Signal(str)

    def run(self):
        try:
            self.succeeded.emit(device_mod.pull_heatmap())
        except Exception as exc:  # noqa: BLE001 - 设备/协议错误统一回报到界面
            self.failed.emit(str(exc))


class DateRangeDialog(QDialog):
    def __init__(self, start: datetime.date, end: datetime.date, parent=None):
        super().__init__(parent)
        self.setWindowTitle("自定义时间段")
        self.setModal(True)
        style_dialog(self)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(12)
        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(QLabel("开始"))
        self._start = QDateEdit(QDate(start.year, start.month, start.day))
        self._start.setCalendarPopup(True)
        self._start.setDisplayFormat("yyyy-MM-dd")
        row.addWidget(self._start)
        row.addSpacing(8)
        row.addWidget(QLabel("结束"))
        self._end = QDateEdit(QDate(end.year, end.month, end.day))
        self._end.setCalendarPopup(True)
        self._end.setDisplayFormat("yyyy-MM-dd")
        row.addWidget(self._end)
        lay.addLayout(row)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("确定")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def date_range(self):
        s = self._start.date()
        e = self._end.date()
        start = datetime.date(s.year(), s.month(), s.day())
        end = datetime.date(e.year(), e.month(), e.day())
        if end < start:
            start, end = end, start
        return start, end


class StatsPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.store = StatsStore()
        self.meter = TypingMeter()
        self._today = datetime.date.today()
        self._range = "today"
        self._last_range = "today"
        self._custom_range = (self._today, self._today)
        self._demo = True
        self._sync_worker = None
        self._link = None
        self._last_local = {}
        self._last_device = {}
        self._sync_pending = False
        self._compact = None
        self._responsive_timer = QTimer(self)
        self._responsive_timer.setSingleShot(True)
        self._responsive_timer.setInterval(0)
        self._responsive_timer.timeout.connect(self._apply_responsive_layout)

        self.settings = SettingsStore()
        self._typing_sound = TypingSoundPlayer()
        self._typing_sound.set_sound(self.settings.get("typing_sound", "blue"))

        self._sync_timeout = QTimer(self)
        self._sync_timeout.setSingleShot(True)
        self._sync_timeout.setInterval(2500)
        self._sync_timeout.timeout.connect(self._on_sync_timeout)

        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.setInterval(150)
        self._refresh_timer.timeout.connect(self._refresh_view)
        self._flush_timer = QTimer(self)
        self._flush_timer.setInterval(5000)
        self._flush_timer.timeout.connect(self.store.flush)
        self._flush_timer.start()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        # 极端窄窗口下允许横向滚动作为兜底,正常/最小窗口由响应式布局完整容纳
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        style_scroll(scroll)
        content = QWidget()
        content.setStyleSheet("background: transparent;")
        root = QVBoxLayout(content)
        root.setContentsMargins(20, 10, 22, 8)
        root.setSpacing(8)
        self._content_root = root
        scroll.setWidget(content)
        outer.addWidget(scroll)
        self._scroll = scroll

        root.addWidget(self._build_topbar())

        stats = QHBoxLayout()
        stats.setSpacing(12)
        self._wpm_card = StatCard(
            "当前速度", [("96", "big"), ("WPM", "small")],
            [("↑ 8%", theme.MINT, True), (" 较昨日", theme.MUTED2, False)],
            "bolt", "cyan", spark=True,
        )
        self._acc_card = StatCard(
            "准确率", [("97.4", "big"), ("%", "small")],
            [("↑ 1.2%", theme.MINT, True), (" 本月最佳 98.1%", theme.MUTED2, False)],
            "shield", "violet",
        )
        self._keys_card = StatCard(
            "今日击键", [("8,642", "big")],
            [("退格 ", theme.MUTED2, False), ("312", theme.WARM_TEXT, False), (" 次 · 回车 426 次", theme.MUTED2, False)],
            "keyboard", "warm",
        )
        self._focus_card = StatCard(
            "专注时长", [("1", "big"), ("h", "small"), ("42", "big"), ("m", "small")],
            [("连续打字 12 分钟 · 番茄钟 3/4", theme.MUTED2, False)],
            "clock", "cyan",
        )
        for card in (self._wpm_card, self._acc_card, self._keys_card, self._focus_card):
            stats.addWidget(card, 1)
        root.addLayout(stats)

        grid = QHBoxLayout()
        grid.setSpacing(12)
        self._grid = grid
        left = QVBoxLayout()
        left.setSpacing(8)
        left.addWidget(self._build_keyboard_card())
        left.addWidget(self._build_chart_card(), 1)
        grid.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(10)
        self._light_card = LightCard()
        self._light_card.setFixedWidth(318)
        self._light_card.brightness_changed.connect(self._on_brightness)
        right.addWidget(self._light_card)
        self._status_card = StatusCard()
        self._status_card.setFixedWidth(318)
        right.addWidget(self._status_card)
        right.addStretch(1)
        grid.addLayout(right)
        root.addLayout(grid, 1)

        foot = make_label("M60 Studio · 数据存储于本机 · 热力图支持从键盘 NVM 同步", 10.5, QFont.Weight.Normal, theme.FAINT, spacing=0.3)
        foot.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(foot)

        self._apply_typing_sound_setting()
        self._refresh_view()
        self._apply_responsive_layout()

    # ---------- 响应式布局 ----------
    def _apply_responsive_layout(self):
        """根据可视宽度切换常规/紧凑尺寸,确保右侧灯光与状态卡完整可见。"""
        if not hasattr(self, "_scroll"):
            return
        viewport_w = self._scroll.viewport().width()
        if viewport_w <= 0:
            viewport_w = self.width()
        compact = viewport_w < 1100
        if compact == self._compact:
            return
        self._compact = compact
        if compact:
            self._content_root.setContentsMargins(12, 6, 12, 4)
            self._content_root.setSpacing(6)
            self._grid.setSpacing(6)
            right_w = 289
            self._kb_foot_grid.setContentsMargins(12, 4, 12, 4)
            self._kb_head_layout.setContentsMargins(12, 8, 12, 0)
            self._kb_head_layout.setSpacing(6)
        else:
            self._content_root.setContentsMargins(20, 10, 22, 8)
            self._content_root.setSpacing(8)
            self._grid.setSpacing(12)
            right_w = 318
            self._kb_foot_grid.setContentsMargins(18, 6, 18, 6)
            self._kb_head_layout.setContentsMargins(18, 10, 18, 0)
            self._kb_head_layout.setSpacing(8)
        self._light_card.setFixedWidth(right_w)
        self._status_card.setFixedWidth(right_w)
        self._layout_footer(compact)
        content = self._scroll.widget()
        if content is not None:
            content.updateGeometry()

    def _layout_footer(self, compact: bool):
        if getattr(self, "_foot_compact", None) == compact:
            return
        self._foot_compact = compact
        grid = self._kb_foot_grid
        for widget in (self._legend, self._sync_label, self._sound_caption, self._sound_combo):
            grid.removeWidget(widget)
        for col in range(6):
            grid.setColumnStretch(col, 0)
        if compact:
            # 窄窗口:图例与音效一行,同步说明独占第二行,保证完整显示不截断
            grid.addWidget(self._legend, 0, 0)
            grid.setColumnStretch(1, 1)
            grid.addWidget(self._sound_caption, 0, 2, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            grid.addWidget(self._sound_combo, 0, 3)
            grid.addWidget(self._sync_label, 1, 0, 1, 4)
        else:
            grid.addWidget(self._legend, 0, 0)
            grid.addWidget(self._sync_label, 0, 1)
            grid.setColumnStretch(2, 1)
            grid.addWidget(self._sound_caption, 0, 3)
            grid.addWidget(self._sound_combo, 0, 4)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not hasattr(self, "_scroll"):
            return
        # 等 QScrollArea 完成布局后再读取 viewport 宽度
        if self._responsive_timer is not None:
            self._responsive_timer.start()

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self._apply_responsive_layout)

    # ---------- 构建 ----------
    def _build_topbar(self) -> QWidget:
        bar = QWidget()
        hl = QHBoxLayout(bar)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(12)
        titles = QVBoxLayout()
        titles.setSpacing(5)
        titles.addWidget(make_label("打字统计", 22, QFont.Weight.DemiBold, spacing=0.2))
        self._sub_label = QLabel()
        self._sub_label.setTextFormat(Qt.TextFormat.RichText)
        self._sub_label.setFont(font(12))
        titles.addWidget(self._sub_label)
        hl.addLayout(titles)
        hl.addStretch(1)
        self._range_seg = SegmentedControl([("today", "今日"), ("week", "本周"), ("custom", "自定义")], "today")
        self._range_seg.changed.connect(self._on_range_changed)
        hl.addWidget(self._range_seg)
        hl.addWidget(Chip('<span style="color:#5ce1e6">●</span> 当前层 <b style="color:#eafcff">普通输入</b>'))
        hl.addWidget(Chip('数据 <b style="color:#eafcff">实时统计</b>'))
        hl.addWidget(Avatar("宋"))
        return bar

    def _build_keyboard_card(self) -> Card:
        card = Card()
        root = QVBoxLayout(card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        head = QWidget()
        self._kb_head = head
        hl = QHBoxLayout(head)
        self._kb_head_layout = hl
        hl.setContentsMargins(18, 10, 18, 0)
        hl.setSpacing(8)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addWidget(make_label("键盘热力图", 14, QFont.Weight.DemiBold, spacing=0.2))
        subtitle = make_label(
            "60 键 · 越暖越频繁 · 橙=导航/翻页 · 青=组合功能",
            11, QFont.Weight.Normal, theme.MUTED,
        )
        subtitle.setToolTip("60 键布局 · 颜色越暖越频繁 · 橙色=导航/翻页 · 青色=组合功能")
        titles.addWidget(subtitle)
        hl.addLayout(titles)
        hl.addStretch(1)
        self._marker_btn = TinyButton("功能标记")
        self._marker_btn.setCheckable(True)
        self._marker_btn.setChecked(True)
        self._marker_btn.setToolTip("显示/隐藏键帽上的导航与组合功能角标")
        style_soft_accent_button(self._marker_btn)
        self._marker_btn.toggled.connect(lambda on: self.keyboard.set_show_markers(on))
        hl.addWidget(self._marker_btn)
        self._sync_btn = TinyButton("从键盘同步")
        self._sync_btn.clicked.connect(self._on_sync_clicked)
        hl.addWidget(self._sync_btn)
        self._seg = SegmentedControl([("heat", "热力图"), ("rgb", "背光预览")], "heat")
        self._seg.changed.connect(self._on_mode_changed)
        hl.addWidget(self._seg)
        root.addWidget(head)

        # 时间范围说明独占一行,避免真实同步后的长文案撑宽标题栏、把右侧卡片挤出可视区
        range_row = QWidget()
        rl = QHBoxLayout(range_row)
        rl.setContentsMargins(18, 2, 18, 0)
        rl.setSpacing(0)
        self._heat_range_label = make_label("", 11, QFont.Weight.Medium, theme.MUTED2)
        self._heat_range_label.setToolTip("当前热力图的统计时间范围")
        rl.addWidget(self._heat_range_label)
        rl.addStretch(1)
        root.addWidget(range_row)

        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(18, 8, 18, 2)
        self.keyboard = KeyboardWidget()
        self.keyboard.set_white_mode(True)
        wl.addWidget(self.keyboard)
        root.addWidget(wrap)

        foot = QWidget()
        self._kb_foot_grid = QGridLayout(foot)
        self._kb_foot_grid.setContentsMargins(18, 6, 18, 6)
        self._kb_foot_grid.setHorizontalSpacing(10)
        self._kb_foot_grid.setVerticalSpacing(4)
        self._legend = LegendScale()
        self._sync_label = make_label("", 11, QFont.Weight.Normal, theme.MUTED2)
        self._sound_caption = make_label("敲击音", 11, QFont.Weight.Normal, theme.MUTED2)
        self._sound_combo = QComboBox()
        self._sound_combo.setFont(font(11))
        for key, label in TYPING_SOUNDS:
            self._sound_combo.addItem(label, key)
        style_combo(self._sound_combo)
        self._sound_combo.setFixedWidth(116)
        self._sound_combo.currentIndexChanged.connect(self._on_typing_sound_changed)
        self._foot_compact = None
        root.addWidget(foot)
        return card

    def _build_chart_card(self) -> Card:
        card = Card()
        root = QVBoxLayout(card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        head = QWidget()
        hl = QHBoxLayout(head)
        hl.setContentsMargins(18, 10, 18, 0)
        hl.setSpacing(12)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addWidget(make_label("分时击键速度", 14, QFont.Weight.DemiBold, spacing=0.2))
        self._chart_desc = make_label(
            "今日 00:00 至当前 · 单位 WPM · 橙色为当前时段",
            11, QFont.Weight.Normal, theme.MUTED,
        )
        titles.addWidget(self._chart_desc)
        hl.addLayout(titles)
        hl.addStretch(1)
        self._avg_chip = Chip('今日 <b style="color:#eafcff">均值 82</b>')
        hl.addWidget(self._avg_chip)
        root.addWidget(head)

        body = QWidget()
        bl = QHBoxLayout(body)
        bl.setContentsMargins(18, 6, 18, 8)
        bl.setSpacing(16)
        self._bars = SpeedBars()
        bl.addWidget(self._bars, 1)
        self._top_keys = TopKeys()
        bl.addWidget(self._top_keys)
        root.addWidget(body, 1)
        return card

    # ---------- 时间范围 ----------
    def _current_range(self):
        today = datetime.date.today()
        if self._range == "week":
            start = today - datetime.timedelta(days=today.weekday())
            return start, today
        if self._range == "custom":
            return self._custom_range
        return today, today

    def _range_text(self, start: datetime.date, end: datetime.date) -> str:
        if start == end:
            return "%d 年 %d 月 %d 日 · %s" % (start.year, start.month, start.day, WEEKDAYS[start.weekday()])
        return "%d 月 %d 日 – %d 月 %d 日" % (start.month, start.day, end.month, end.day)

    def _on_range_changed(self, key: str):
        if key == "custom":
            dlg = DateRangeDialog(self._custom_range[0], self._custom_range[1], self)
            if dlg.exec() != QDialog.DialogCode.Accepted:
                self._range_seg.set_current(self._last_range)
                return
            self._custom_range = dlg.date_range()
        self._range = key
        self._last_range = key
        self._refresh_view()

    # ---------- 数据刷新 ----------
    def _top_items(self, source: dict):
        if not source:
            return []
        items = sorted(source.items(), key=lambda kv: kv[1], reverse=True)[:5]
        peak = max(1, items[0][1])
        return [(key_label(code), int(round(v / float(peak) * 100)), "{:,}".format(v)) for code, v in items]

    def _refresh_view(self):
        today = datetime.date.today()
        self._today = today
        start, end = self._current_range()
        agg = self.store.aggregate(start, end)
        today_day = self.store.load_day(today.isoformat())
        is_today = self._range == "today"
        # 仅当全库没有任何真实记录时展示演示数据;一旦有过真实打字/同步,空区间显示真实 0 值
        demo = not agg["has_data"] and not self.store.has_any_data()
        self._demo = demo

        if demo:
            wpm, acc, keys_total = 96, 97.4, 8642
            backspace, enter = 312, 426
            focus_seconds, streak, pomo = 6120, 12, "3/4"
            heat = dict(DEMO_HEAT)
            hours, hot = list(HOURS), NOW_HOUR
            top_items = TOP_KEYS
            self._sync_label.setText("演示数据 · 敲击键盘或点击「从键盘同步」切换为真实数据")
            self._avg_chip.setText('今日 <b style="color:#eafcff">均值 82</b>')
            self._chart_desc.setText("今日 00:00 至当前 · 单位 WPM · 橙色为当前时段")
            self._heat_range_label.setText("热力图时间范围：演示数据（示例，不来自真实记录）")
            self._heat_range_label.setToolTip(self._heat_range_label.text())
        else:
            keys_total = sum(agg["keys"].values())
            backspace, enter = agg["backspace"], agg["enter"]
            focus_seconds = agg["focus_seconds"]
            streak = self.meter.session_minutes() if is_today else 0
            acc = max(0.0, min(100.0, 100.0 - (backspace / float(keys_total) * 100.0))) if keys_total else 0.0
            wpm = agg["wpm"] or (self.meter.wpm() if is_today else 0)
            heat = normalize_heat(agg["heat"])
            hours = agg["hours"]
            hot = datetime.datetime.now().hour if is_today else -1
            top_source = agg["heat"] if agg["heat"] else agg["keys"]
            top_items = self._top_items(top_source)
            pomo = "%d 个" % int(agg.get("pomodoro", 0))
            if is_today and today_day["heat_source"] == "nvm":
                total_heat = sum(today_day["heat"].values())
                self._sync_label.setText("已从键盘同步 · 累计 {:,} 次击键".format(total_heat))
            elif is_today and today_day["keys"]:
                self._sync_label.setText("本地实时统计 · 今日 {:,} 次击键".format(sum(today_day["keys"].values())))
            else:
                self._sync_label.setText("该时间段暂无本地记录")
            active_hours = [v for v in hours if v > 0]
            avg = int(round(sum(active_hours) / float(len(active_hours)))) if active_hours else 0
            self._avg_chip.setText('%s <b style="color:#eafcff">均值 %d</b>' % ("今日" if is_today else "区间", avg))
            if is_today:
                self._chart_desc.setText("今日 00:00 至当前 · 单位 WPM · 橙色为当前时段")
            else:
                self._chart_desc.setText("%s · 单位 WPM · 按小时均值" % self._range_text(start, end))
            self._heat_range_label.setText(self._heat_range_text(start, end, is_today, agg))
            self._heat_range_label.setToolTip(self._heat_range_label.text())

        # 顶部副标题
        if is_today:
            date_text = "%d 年 %d 月 %d 日 · %s" % (today.year, today.month, today.day, WEEKDAYS[today.weekday()])
        else:
            date_text = self._range_text(start, end)
        status_html = ('<span style="color:#ffb020">● 演示数据模式</span>' if demo
                       else '<span style="color:#7ee8c0">● 数据实时同步</span>')
        self._sub_label.setText(
            '<span style="color:#7c8699">%s</span>&nbsp;&nbsp;%s' % (date_text, status_html)
        )

        # 指标卡
        self._wpm_card.set_value([(str(wpm), "big"), ("WPM", "small")])
        if demo:
            self._wpm_card.set_foot([("↑ 8%", theme.MINT, True), (" 较昨日", theme.MUTED2, False)])
        else:
            self._wpm_card.set_foot([("实时统计" if is_today else "区间末次", theme.MUTED2, False)])
        self._acc_card.set_value([("%.1f" % acc, "big"), ("%", "small")])
        if demo:
            self._acc_card.set_foot([("↑ 1.2%", theme.MINT, True), (" 本月最佳 98.1%", theme.MUTED2, False)])
        else:
            self._acc_card.set_foot([("按退格率估算", theme.MUTED2, False)])
        self._keys_card.set_value([("{:,}".format(keys_total), "big")])
        self._keys_card.set_foot([
            ("退格 ", theme.MUTED2, False),
            (str(backspace), theme.WARM_TEXT, False),
            (" 次 · 回车 %d 次" % enter, theme.MUTED2, False),
        ])
        fh = focus_seconds // 3600
        fm = (focus_seconds % 3600) // 60
        self._focus_card.set_value([(str(fh), "big"), ("h", "small"), (str(fm), "big"), ("m", "small")])
        self._focus_card.set_foot([("连续打字 %d 分钟 · 番茄钟 %s" % (streak, pomo), theme.MUTED2, False)])

        self.keyboard.set_heat(heat)
        self._bars.set_data(hours, hot)
        self._top_keys.set_items(top_items)

    def _heat_range_text(self, start: datetime.date, end: datetime.date, is_today: bool, agg: dict) -> str:
        """生成热力图统计时间范围说明(标注在键盘热力图上方)。"""
        if is_today:
            if agg.get("heat_source") == "nvm":
                synced = agg.get("heat_synced_at") or "时间未记录"
                extra = " + 本地实时击键" if agg.get("keys") else ""
                return "热力图时间范围：键盘 NVM 累计%s（自计数清零起，无明确起点）· 同步于 %s" % (extra, synced)
            now_hm = datetime.datetime.now().strftime("%H:%M")
            return "热力图时间范围：%s 00:00 — 现在 %s" % (start.isoformat(), now_hm)
        today = datetime.date.today()
        if end == today:
            now_hm = datetime.datetime.now().strftime("%m-%d %H:%M")
            return "热力图时间范围：%s 00:00 — 现在 %s" % (start.isoformat(), now_hm)
        if start == end:
            return "热力图时间范围：%s 00:00 — 23:59" % start.isoformat()
        return "热力图时间范围：%s 00:00 — %s 23:59" % (start.isoformat(), end.isoformat())

    # ---------- 打字音效 ----------
    def apply_typing_sound_setting(self, key: str = None, preview: bool = False):
        """重新读取偏好并立即应用音效;preview=True 时选择后立刻试听。"""
        self.settings.load()
        active_key = key or self.settings.get("typing_sound", "blue")
        self._typing_sound.set_sound(active_key)
        idx = self._sound_combo.findData(active_key)
        if idx >= 0:
            self._sound_combo.blockSignals(True)
            self._sound_combo.setCurrentIndex(idx)
            self._sound_combo.blockSignals(False)
        if preview and active_key != "off":
            self._typing_sound.play()

    def _apply_typing_sound_setting(self):
        self.apply_typing_sound_setting()

    def _on_typing_sound_changed(self, index: int):
        key = self._sound_combo.itemData(index)
        if not key:
            return
        self.settings.set("typing_sound", key)
        self._typing_sound.set_sound(key)
        self._typing_sound.play()

    # ---------- 设备连接 ----------
    def set_link(self, link):
        self._link = link
        link.key_event.connect(self._on_device_key)
        link.heat_received.connect(self._on_heat_received)
        link.light_state.connect(self._on_light_state)
        link.connected_changed.connect(self._on_link_connected)
        self._light_card.preset_changed.connect(self._on_light_preset)
        self._light_card.brightness_changed.connect(self._on_light_brightness)
        self._light_card.hue_changed.connect(self._on_light_hue)
        self._on_link_connected(link.is_connected())

    def _on_link_connected(self, connected: bool):
        self._status_card.grid.set_cells([
            ("当前模式", "普通输入", "可切换"),
            ("当前层", "普通输入", ""),
            ("LED 背光", "64 颗 · 72%", ""),
            ("连接状态", "USB-C" if connected else "未连接", "稳定" if connected else ""),
        ])
        if connected and self._link is not None:
            self._link.request_state()

    def _on_light_state(self, state: dict):
        mode = int(state.get("mode", 0))
        enabled = bool(state.get("enabled", True))
        val = int(state.get("val", 128))
        hue = int(state.get("hue", 0))
        sat = int(state.get("sat", 255))
        pct = int(round(val / 255.0 * 100)) if (enabled and mode != 0) else 0
        self._status_card.grid.set_cells([
            ("当前模式", "普通输入", "可切换"),
            ("当前层", "普通输入", ""),
            ("LED 背光", "64 颗 · %d%%" % pct, ""),
            ("连接状态", "USB-C", "稳定"),
        ])
        self._light_card.set_state(mode, val, hue, sat)

    def _on_light_preset(self, mode: int):
        if self._link is not None and self._link.is_connected():
            self._link.set_mode(mode)

    def _on_light_brightness(self, percent: int):
        self.keyboard.set_glow_opacity(percent / 100.0 * 0.7)
        if self._link is not None and self._link.is_connected():
            self._link.set_brightness(max(1, min(255, int(round(percent / 100.0 * 255)))))

    def _on_light_hue(self, deg: int):
        if self._link is not None and self._link.is_connected():
            self._link.set_hue(hue_deg_to_byte(deg))

    def _on_device_key(self, index: int, pressed: int):
        if not pressed:
            return
        code = MATRIX_TO_CODE.get(index)
        if not code:
            return
        now = time.time()
        if now - self._last_local.get(code, 0.0) < 0.08:
            self._last_device[code] = now
            return
        self._last_device[code] = now
        self.handle_key(code, repeat=False, source="device")

    # ---------- 交互 ----------
    def _on_mode_changed(self, mode: str):
        self.keyboard.set_mode(mode)
        self._legend.set_dimmed(mode == "rgb")

    def _on_brightness(self, value: int):
        self.keyboard.set_glow_opacity(value / 100.0 * 0.7)

    def _on_sync_clicked(self):
        if self._sync_worker is not None and self._sync_worker.isRunning():
            return
        self._sync_btn.setEnabled(False)
        self._sync_btn.setText("同步中…")
        if self._link is not None and self._link.is_connected():
            self._sync_pending = True
            self._sync_label.setText("正在读取键盘热力图…")
            self._link.request_heat()
            self._sync_timeout.start()
            return
        self._start_repl_sync()

    def _start_repl_sync(self):
        self._sync_label.setText("正在读取键盘 NVM…")
        worker = SyncWorker(self)
        worker.succeeded.connect(self._on_sync_ok)
        worker.failed.connect(self._on_sync_fail)
        worker.finished.connect(self._on_sync_finished)
        self._sync_worker = worker
        worker.start()

    def _on_sync_timeout(self):
        if not self._sync_pending:
            return
        self._sync_pending = False
        self._start_repl_sync()

    def _on_heat_received(self, result: dict):
        self._sync_timeout.stop()
        self._sync_pending = False
        self._on_sync_ok(result)

    def _reset_sync_button(self):
        self._sync_btn.setEnabled(True)
        self._sync_btn.setText("从键盘同步")

    def _on_sync_finished(self):
        if self._sync_worker is not None:
            self._sync_worker.deleteLater()
            self._sync_worker = None

    def _on_sync_ok(self, result: dict):
        self._sync_pending = False
        self._sync_timeout.stop()
        counts = result.get("counts", {})
        self.store.set_heat(counts, "nvm", self._today.isoformat())
        self.store.flush()
        self._reset_sync_button()
        self._refresh_view()

    def _on_sync_fail(self, message: str):
        self._sync_pending = False
        self._sync_timeout.stop()
        self._reset_sync_button()
        self._sync_label.setText("同步失败: %s" % message[:48])

    def handle_key(self, code: str, repeat: bool = False, source: str = "local"):
        self.keyboard.flash_key(code)
        if repeat or code in MODIFIER_CODES:
            return
        now = time.time()
        if source == "local":
            if now - self._last_device.get(code, 0.0) < 0.08:
                self._last_local[code] = now
                return
            self._last_local[code] = now
        if self._typing_sound.key != "off":
            self._typing_sound.play()
        today = datetime.date.today()
        date_str = today.isoformat()
        hour = datetime.datetime.now().hour
        res = self.meter.add(now)
        self.store.record_key(code, date_str)
        self.store.record_focus_delta(res["delta"], date_str)
        self.store.record_hour(hour, res["wpm"], date_str)
        self.store.record_wpm(res["wpm"], date_str)
        self._refresh_timer.start()

    def reload(self):
        self.store.flush()
        self.store = StatsStore()
        self.settings.load()
        self._apply_typing_sound_setting()
        self._refresh_view()

    def shutdown(self):
        self._refresh_timer.stop()
        self._flush_timer.stop()
        self._sync_timeout.stop()
        self.store.flush()
        if self._sync_worker is not None and self._sync_worker.isRunning():
            self._sync_worker.wait(3000)
