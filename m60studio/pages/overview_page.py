# -*- coding: utf-8 -*-
"""布局总览页(M7):5 层键位映射可视化 + 实时设备状态 + 按键详情。"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPen,
                           QTransform)
from PySide6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import theme
from ..core import device as device_mod
from ..core import layers as layers_mod
from ..core import light as light_mod
from ..core.stats import MATRIX_TO_CODE
from ..keyboard_layout import ALL_KEYS, KEYMAP
from ..widgets.common import (Card, Chip, SegmentedControl, font, make_label, rounded_path,
                              style_scroll)
from ..widgets.keyboard import KeyboardWidget
from .stats_page import StatusGrid

CN_NUM = ["一", "二", "三", "四", "五"]


class StackedLayersWidget(QWidget):
    """5 层键位地铁图式立体叠放:同键纵向对齐,整体做等距倾斜。"""

    key_clicked = Signal(str)
    layer_clicked = Signal(int)

    # 倾斜与层间距参数(相对键宽 ux 的比例)
    SHEAR_RATIO = 0.24
    UY_RATIO = 0.56
    LAYER_GAP = 14.0
    TOP_PAD = 8.0
    BOTTOM_PAD = 8.0
    LABEL_W = 88.0
    MX = 6.0

    def __init__(self, parent=None):
        super().__init__(parent)
        self._bright = set(range(layers_mod.LAYER_COUNT))
        self._selected = None
        self._hover = None
        self._flash = set()
        self._geom = None
        self.setFixedHeight(620)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._flash_timer = QTimer(self)
        self._flash_timer.setSingleShot(True)
        self._flash_timer.setInterval(180)
        self._flash_timer.timeout.connect(self._clear_flash)

    # ---------- 外部接口 ----------
    def set_bright_layers(self, layers):
        valid = {int(i) for i in layers if 0 <= int(i) < layers_mod.LAYER_COUNT}
        if not valid:
            return
        if valid != self._bright:
            self._bright = valid
            self.update()

    def _visible_layers(self):
        return sorted(self._bright)

    def set_selected_code(self, code):
        self._selected = code
        self.update()

    def flash_code(self, code: str):
        self._flash.add(code)
        self._flash_timer.start()
        self.update()

    def _clear_flash(self):
        self._flash.clear()
        self.update()

    # ---------- 几何 ----------
    def _compute_geom(self, w: float) -> dict:
        avail_w = max(140.0, w - self.LABEL_W - self.MX * 2)
        # 预留倾斜(5 行 × shear)带来的右侧额外宽度,避免最右列键帽被裁切
        ux = avail_w / (15.0 + 5.0 * self.SHEAR_RATIO)
        uy = ux * self.UY_RATIO
        shear = ux * self.SHEAR_RATIO
        plane_h = 5.0 * uy
        step = plane_h + self.LAYER_GAP
        return {
            "label_w": self.LABEL_W, "mx": self.MX, "ux": ux, "uy": uy, "shear": shear,
            "plane_h": plane_h, "step": step,
            "origin_x": self.MX + self.LABEL_W, "origin_y": self.TOP_PAD,
        }

    def _needed_height(self, w: float) -> int:
        # 始终按 5 个图层槽位预留高度:隐藏某层时保留空槽位,避免整张图突然缩放/重排
        g = self._compute_geom(w)
        count = layers_mod.LAYER_COUNT
        total = self.TOP_PAD + g["plane_h"] + (count - 1) * g["step"] + self.BOTTOM_PAD
        return int(total + 0.999)

    def heightForWidth(self, w: int) -> int:
        return self._needed_height(float(w))

    def resizeEvent(self, event):
        need = self._needed_height(float(self.width()))
        if self.height() != need:
            self.setFixedHeight(need)
        super().resizeEvent(event)

    def _layer_transform(self, i: int) -> QTransform:
        g = self._geom
        return QTransform(g["ux"], 0, g["shear"], g["uy"],
                          g["origin_x"], g["origin_y"] + i * g["step"])

    @staticmethod
    def _display_label(k, labels: dict, active: set, selected: bool) -> str:
        """选中键在所有可见层都必须显示字符,透明层回退到键帽自身主刻字。"""
        text = labels.get(k.code, "")
        transparent = (not text) or text in ("___", "—", "NO")
        if not active and not selected:
            return ""
        if transparent:
            return (k.main or k.code) if selected else ""
        return text

    @staticmethod
    def _connector_segments(visible, g) -> list:
        """返回连接线可绘制的纵向区间:仅位于相邻可见层板之间的空隙。"""
        segments = []
        uy = g["uy"]
        pad = 1.0
        for upper, lower in zip(visible, visible[1:]):
            # 层板在屏幕上的纵向范围:local y 0.05..5.05
            plate_bottom = g["origin_y"] + upper * g["step"] + 5.05 * uy
            next_plate_top = g["origin_y"] + lower * g["step"] + 0.05 * uy
            y0 = plate_bottom + pad
            y1 = next_plate_top - pad
            if y1 > y0 + 0.5:
                segments.append((y0, y1))
        return segments

    def _screen_center(self, row: int, k) -> QPointF:
        g = self._geom
        cx = k.x + k.w / 2.0
        cy = k.y + 0.5
        return QPointF(g["origin_x"] + cx * g["ux"] + cy * g["shear"],
                       g["origin_y"] + row * g["step"] + cy * g["uy"])

    def _hit_test(self, pos: QPointF):
        g = self._geom
        if not g:
            return None
        visible = self._visible_layers()
        # 左侧图层标签区域(仅可见层,保持在各自固定槽位)
        if pos.x() < g["origin_x"] - 2:
            for layer_idx in visible:
                cy = g["origin_y"] + layer_idx * g["step"] + g["plane_h"] / 2.0
                if abs(pos.y() - cy) <= max(22.0, g["plane_h"] / 2.0):
                    return ("layer", layer_idx)
            return None
        # 从最前(最下方可见层)往上命中,隐藏层保留空槽位不参与命中
        for layer_idx in reversed(visible):
            oy = g["origin_y"] + layer_idx * g["step"]
            ly = (pos.y() - oy) / g["uy"]
            if not (0.0 <= ly <= 5.0):
                continue
            lx = (pos.x() - g["origin_x"] - ly * g["shear"]) / g["ux"]
            if not (0.0 <= lx <= 15.0):
                continue
            for k in ALL_KEYS:
                if k.x <= lx <= k.x + k.w and k.y <= ly <= k.y + 1.0:
                    return ("key", layer_idx, k.code)
        return None

    # ---------- 交互 ----------
    def mouseMoveEvent(self, event):
        hit = self._hit_test(event.position())
        hover = hit[2] if hit and hit[0] == "key" else None
        new_hover = (hover, hit[1]) if hit and hit[0] == "key" else None
        if new_hover != self._hover:
            self._hover = new_hover
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        if self._hover is not None:
            self._hover = None
            self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            hit = self._hit_test(event.position())
            if hit and hit[0] == "layer":
                self.layer_clicked.emit(hit[1])
                return
            if hit and hit[0] == "key":
                self.key_clicked.emit(hit[2])
                return
        super().mousePressEvent(event)

    # ---------- 绘制 ----------
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w = float(self.width())
        g = self._compute_geom(w)
        self._geom = g
        ux, uy, shear = g["ux"], g["uy"], g["shear"]
        visible = self._visible_layers()

        # 隐藏层保留空槽位(不重排/不缩放);层板使用中性色,
        # 颜色只填充在键帽矩形内部,且画笔必须为 cosmetic,避免 1 单位粗边把色块撑大
        for i in range(layers_mod.LAYER_COUNT):
            if i not in self._bright:
                continue
            active = layers_mod.layer_active_codes(i)
            p.save()
            p.setTransform(self._layer_transform(i))
            plate_pen = QPen(theme.soft(30), 1)
            plate_pen.setCosmetic(True)
            p.setPen(plate_pen)
            p.setBrush(QColor(255, 255, 255, 7))
            p.drawRoundedRect(QRectF(0.03, 0.05, 15.0, 5.0), 0.16, 0.16)

            gap = 0.10
            for k in ALL_KEYS:
                code = k.code
                is_active = code in active
                rect = QRectF(k.x + gap / 2, k.y + gap / 2, max(0.2, k.w - gap), 1.0 - gap)
                fill_rect = rect.adjusted(0.012, 0.012, -0.012, -0.012)
                pen = QPen(theme.soft(26), 1)
                pen.setCosmetic(True)
                if code in self._flash:
                    pen = QPen(QColor(255, 160, 80, 235), 1)
                    pen.setCosmetic(True)
                    p.setPen(pen)
                    p.setBrush(QColor(255, 140, 70, 165))
                elif self._selected == code:
                    pen = QPen(QColor(255, 107, 69, 235), 1)
                    pen.setCosmetic(True)
                    p.setPen(pen)
                    p.setBrush(QColor(255, 107, 69, 78))
                elif is_active:
                    pen = QPen(QColor(92, 225, 230, 155), 1)
                    pen.setCosmetic(True)
                    p.setPen(pen)
                    p.setBrush(QColor(92, 225, 230, 60))
                else:
                    p.setPen(pen)
                    p.setBrush(theme.soft(10))
                p.drawRoundedRect(fill_rect, 0.065, 0.065)
            p.restore()

        # 同键纵向对应连接线:只在相邻可见层板的空隙中绘制,
        # 绝不穿过键帽/字符区域,避免遮挡任何按键文字
        focus_code = self._selected or (self._hover[0] if self._hover else None)
        if focus_code in KEYMAP and len(visible) >= 2:
            key = KEYMAP[focus_code]
            cx = key.x + key.w / 2.0
            cy = key.y + 0.5
            sx = g["origin_x"] + cx * ux + cy * shear
            pen = QPen(QColor(255, 122, 89, 210), 1.5, Qt.PenStyle.DashLine)
            pen.setCosmetic(True)
            p.setPen(pen)
            for y_gap0, y_gap1 in self._connector_segments(visible, g):
                p.drawLine(QPointF(sx, y_gap0), QPointF(sx, y_gap1))

        # 键帽文字:显示当前层的生效标签;选中键在所有层都显示字符(透明层回退到键帽主刻字),
        # 使用主题前景色保证在橙色选中填充上依然清晰可读
        for i in visible:
            labels = layers_mod.layer_labels(i)
            active = layers_mod.layer_active_codes(i)
            for k in ALL_KEYS:
                selected = self._selected == k.code
                text = self._display_label(k, labels, active, selected)
                if not text:
                    continue
                center = self._screen_center(i, k)
                fs = max(7.0, min(10.5, ux * 0.235))
                if len(text) >= 4:
                    fs *= 0.84
                elif len(text) >= 3:
                    fs *= 0.92
                p.setFont(font(fs, QFont.Weight.Bold if selected else QFont.Weight.DemiBold))
                p.setPen(QColor(theme.TEXT))
                box_w = max(8.0, ux * k.w - 2)
                box = QRectF(center.x() - box_w / 2.0, center.y() - uy / 2.0, box_w, uy)
                p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

        # 左侧图层标签(保持在各自槽位;隐藏层空出位置)
        for i in visible:
            cy = g["origin_y"] + i * g["step"] + g["plane_h"] / 2.0
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(theme.accent_alpha(220))
            p.drawRoundedRect(QRectF(2, cy - 17, 3, 34), 1.5, 1.5)
            p.setFont(font(11.5, QFont.Weight.DemiBold))
            p.setPen(QColor(theme.ACCENT))
            p.drawText(QRectF(12, cy - 17, g["label_w"] - 14, 17),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       "L%d · 第%s层" % (i, CN_NUM[i]))
            name = layers_mod.layer_name(i)
            fm = QFontMetricsF(font(9.5))
            p.setFont(font(9.5))
            p.setPen(QColor(theme.SECONDARY))
            p.drawText(QRectF(12, cy + 1, g["label_w"] - 14, 16),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       fm.elidedText(name, Qt.TextElideMode.ElideRight, g["label_w"] - 16))

LAYER_DESCS = [
    "默认输入层：字母、数字、符号与修饰键",
    "功能层：F1–F12、方向键、Del、BOOT、宏 0",
    "导航 / 媒体层：方向键、PgUp/PgDn、音量控制",
    "蓝牙 / 灯效层：BT 通道切换、RGB 灯效、USB 切换",
    "Shift 符号层：D / B 键临时符号与分号",
]


class LayerButton(QAbstractButton):
    def __init__(self, index: int, name: str, desc: str, parent=None):
        super().__init__(parent)
        self._index = index
        self._name = name
        self._desc = desc
        self.setCheckable(True)
        self.setFixedHeight(47)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        on = self.isChecked()
        hover = self.underMouse()
        path = rounded_path(r, 10)
        g = QLinearGradient(0, 0, 0, self.height())
        if on:
            g.setColorAt(0.0, theme.accent_alpha(44 if hover else 36))
            g.setColorAt(1.0, theme.accent_alpha(14))
            p.setPen(QPen(theme.accent_alpha(165), 1))
        else:
            g.setColorAt(0.0, theme.soft(7 if hover else 4))
            g.setColorAt(1.0, theme.soft(2))
            p.setPen(QPen(theme.soft(24 if hover else 12), 1))
        p.fillPath(path, QBrush(g))
        p.drawPath(path)
        # 左侧亮条与右侧选中圆点,一眼区分选中/未选中
        if on:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(theme.accent_alpha(230))
            p.drawRoundedRect(QRectF(6, 10, 3, self.height() - 20), 1.5, 1.5)
        cx, cy = self.width() - 17.0, self.height() / 2.0
        if on:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(theme.accent_alpha(235))
            p.drawEllipse(QPointF(cx, cy), 4.5, 4.5)
        else:
            p.setPen(QPen(theme.soft(75), 1.4))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(cx, cy), 4.5, 4.5)
        p.setFont(font(12, QFont.Weight.DemiBold, spacing=0.2))
        p.setPen(QColor(theme.STRONG) if on else QColor(theme.MUTED2))
        p.drawText(QRectF(16, 4, self.width() - 40, 19), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   "L%d · %s" % (self._index, self._name))
        p.setFont(font(9.5))
        p.setPen(QColor(theme.SECONDARY if on else theme.FAINT))
        p.drawText(QRectF(16, 22, self.width() - 40, 17), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self._desc)


class OverviewPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._link = None
        self._layer = 0
        self._view_mode = "stack"
        self._bright_layers = set(range(layers_mod.LAYER_COUNT))
        self._selected_code = None
        self._state = {}

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        style_scroll(scroll)
        content = QWidget()
        content.setStyleSheet("background: transparent;")
        root = QVBoxLayout(content)
        root.setContentsMargins(20, 10, 22, 10)
        root.setSpacing(10)
        scroll.setWidget(content)
        outer.addWidget(scroll)
        self._scroll = scroll

        root.addWidget(self._build_topbar())

        grid = QHBoxLayout()
        grid.setSpacing(12)
        left = QVBoxLayout()
        left.setSpacing(12)
        left.addWidget(self._build_keyboard_card())
        left.addStretch(1)
        grid.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(12)
        self._layer_card = self._build_layer_card()
        self._layer_card.setFixedWidth(318)
        right.addWidget(self._layer_card)
        self._status_card = self._build_status_card()
        self._status_card.setFixedWidth(318)
        right.addWidget(self._status_card)
        self._detail_card = self._build_detail_card()
        self._detail_card.setFixedWidth(318)
        right.addWidget(self._detail_card)
        right.addStretch(1)
        grid.addLayout(right)
        root.addLayout(grid, 1)

        self._apply_layer()
        self._update_detail()
        self._update_status()

    # ---------- 构建 ----------
    def _build_topbar(self) -> QWidget:
        bar = QWidget()
        hl = QHBoxLayout(bar)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(12)
        titles = QVBoxLayout()
        titles.setSpacing(5)
        titles.addWidget(make_label("布局总览", 22, QFont.Weight.DemiBold, spacing=0.2))
        titles.addWidget(make_label(
            "M60 标准 60% 布局 · 5 层键位映射 · 实时设备状态",
            12, QFont.Weight.Normal, theme.MUTED,
        ))
        hl.addLayout(titles)
        hl.addStretch(1)
        self._view_seg = SegmentedControl([
            ("stack", "立体叠层"), ("single", "单层查看"),
        ], "stack")
        self._view_seg.changed.connect(self._on_view_changed)
        hl.addWidget(self._view_seg)
        self._conn_chip = Chip('<span style="color:#7c8699">●</span> M60 未连接')
        hl.addWidget(self._conn_chip)
        return bar

    def _build_keyboard_card(self) -> Card:
        card = Card()
        root = QVBoxLayout(card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        head = QWidget()
        hl = QHBoxLayout(head)
        hl.setContentsMargins(18, 16, 18, 0)
        hl.setSpacing(12)
        titles = QVBoxLayout()
        titles.setSpacing(4)
        self._kb_title = make_label("5 层立体键位图", 14, QFont.Weight.DemiBold, spacing=0.2)
        titles.addWidget(self._kb_title)
        self._kb_desc = make_label("5 层地铁图式叠放 · 右侧勾选显示图层(取消即隐藏) · 点击按键查看详情", 11, QFont.Weight.Normal, theme.MUTED)
        titles.addWidget(self._kb_desc)
        hl.addLayout(titles)
        hl.addStretch(1)
        self._layer_chip = Chip('<b style="color:#eafcff">5 层全部点亮</b>')
        hl.addWidget(self._layer_chip)
        root.addWidget(head)

        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(16, 4, 16, 0)
        self.stack_view = StackedLayersWidget()
        self.stack_view.key_clicked.connect(self._on_key_clicked)
        self.stack_view.layer_clicked.connect(self._on_layer_clicked)
        wl.addWidget(self.stack_view)
        self._single_view = KeyboardWidget()
        self._single_view.key_pressed.connect(self._on_key_clicked)
        self._single_view.hide()
        wl.addWidget(self._single_view)
        root.addWidget(wrap)

        foot = QWidget()
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(18, 4, 18, 12)
        fl.setSpacing(12)
        self._kb_foot = make_label("青色 = 各层生效键(仅填充键帽区域) · 橙色虚线 = 同键纵向对应 · 右侧点击可隐藏/显示图层", 11, QFont.Weight.Normal, theme.MUTED2)
        fl.addWidget(self._kb_foot)
        fl.addStretch(1)
        fl.addWidget(make_label("点击左侧层名可切换聚焦", 11, QFont.Weight.Normal, theme.MUTED2))
        root.addWidget(foot)
        return card

    def _build_layer_card(self) -> Card:
        card = Card()
        root = QVBoxLayout(card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        head = QWidget()
        hl = QVBoxLayout(head)
        hl.setContentsMargins(18, 14, 18, 0)
        hl.setSpacing(3)
        hl.addWidget(make_label("图层", 14, QFont.Weight.DemiBold, spacing=0.2))
        self._layer_hint = make_label("多选：取消勾选的层隐藏并保留空位，不改变整体布局", 11, QFont.Weight.Normal, theme.MUTED)
        hl.addWidget(self._layer_hint)
        root.addWidget(head)
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(18, 10, 18, 14)
        bl.setSpacing(6)
        self._layer_buttons = []
        for i in range(layers_mod.LAYER_COUNT):
            name = layers_mod.layer_name(i)
            desc = LAYER_DESCS[i] if i < len(LAYER_DESCS) else ""
            btn = LayerButton(i, name, desc)
            btn.setChecked(True)
            self._layer_buttons.append(btn)
            bl.addWidget(btn)
            btn.clicked.connect(lambda checked=False, idx=i: self._on_layer_clicked(idx))
        root.addWidget(body)
        return card

    def _build_status_card(self) -> Card:
        card = Card()
        root = QVBoxLayout(card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        head = QWidget()
        hl = QVBoxLayout(head)
        hl.setContentsMargins(18, 14, 18, 0)
        hl.setSpacing(3)
        hl.addWidget(make_label("设备状态", 14, QFont.Weight.DemiBold, spacing=0.2))
        hl.addWidget(make_label("来自 M60 的实时运行参数", 11, QFont.Weight.Normal, theme.MUTED))
        root.addWidget(head)
        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(16, 10, 16, 14)
        wl.setSpacing(8)
        self._status_grid = StatusGrid([
            ("当前模式", "普通输入", ""),
            ("当前层", "L0 普通输入", ""),
            ("LED 背光", "—", ""),
            ("连接状态", "未连接", ""),
        ])
        wl.addWidget(self._status_grid)
        self._device_label = make_label("", 11, QFont.Weight.Normal, theme.MUTED)
        self._device_label.setWordWrap(True)
        wl.addWidget(self._device_label)
        root.addWidget(wrap)
        return card

    def _build_detail_card(self) -> Card:
        card = Card()
        root = QVBoxLayout(card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        head = QWidget()
        hl = QVBoxLayout(head)
        hl.setContentsMargins(18, 14, 18, 0)
        hl.setSpacing(3)
        hl.addWidget(make_label("键位详情", 14, QFont.Weight.DemiBold, spacing=0.2))
        hl.addWidget(make_label("点击键盘上的按键查看各层动作", 11, QFont.Weight.Normal, theme.MUTED))
        root.addWidget(head)
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(18, 10, 18, 14)
        bl.setSpacing(5)
        self._detail_title = make_label("未选择按键", 13, QFont.Weight.DemiBold, theme.STRONG)
        bl.addWidget(self._detail_title)
        self._detail_rows = []
        for i in range(layers_mod.LAYER_COUNT):
            lbl = make_label("", 11, QFont.Weight.Normal, theme.SECONDARY)
            bl.addWidget(lbl)
            self._detail_rows.append(lbl)
        root.addWidget(body)
        return card

    # ---------- 视图 / 图层 ----------
    def _sync_layer_buttons(self):
        for i, btn in enumerate(self._layer_buttons):
            on = (i == self._layer) if self._view_mode == "single" else (i in self._bright_layers)
            btn.setChecked(on)
            btn.update()

    def _on_view_changed(self, key: str):
        self._view_mode = "single" if key == "single" else "stack"
        if self._view_mode == "single":
            if self._layer not in self._bright_layers and self._bright_layers:
                self._layer = min(self._bright_layers)
            self.stack_view.hide()
            self._single_view.show()
            self._kb_title.setText("单层键位图")
            self._layer_hint.setText("单选：点击图层切换要查看的单层键位")
            self._kb_foot.setText("高亮色 = 当前层生效键 · 灰色键 = 透明（沿用下层） · 点击按键查看 5 层动作")
        else:
            self._single_view.hide()
            self.stack_view.show()
            self._kb_title.setText("5 层立体键位图")
            self._layer_hint.setText("多选：取消勾选的层隐藏并保留空位，不改变整体布局")
            self._kb_foot.setText("青色 = 各层生效键(仅填充键帽区域) · 橙色虚线 = 同键纵向对应 · 右侧点击可隐藏/显示图层")
        self._sync_layer_buttons()
        self._apply_layer()
        self._update_detail()
        self._update_status()

    def _on_layer_clicked(self, idx: int):
        if not (0 <= idx < layers_mod.LAYER_COUNT):
            return
        if self._view_mode == "single":
            self._layer = idx
            self._sync_layer_buttons()
            self._apply_layer()
            self._update_detail()
            self._update_status()
            return
        if idx in self._bright_layers:
            if len(self._bright_layers) <= 1:
                self._sync_layer_buttons()
                return
            self._bright_layers.remove(idx)
        else:
            self._bright_layers.add(idx)
        self._layer = idx
        self._sync_layer_buttons()
        self._apply_layer()
        self._update_status()

    def _apply_layer(self):
        self.stack_view.set_selected_code(self._selected_code)
        if self._view_mode == "single":
            raw_labels = layers_mod.layer_labels(self._layer)
            active = layers_mod.layer_active_codes(self._layer)
            labels = {k.code: (raw_labels.get(k.code, "") if k.code in active else "") for k in ALL_KEYS}
            self._single_view.set_labels(labels, hide_secondary=True)
            colors = {k.code: ((38, 110, 120) if k.code in active else (0, 0, 0)) for k in ALL_KEYS}
            self._single_view.set_key_colors(colors)
            if self._selected_code:
                self._single_view.set_selection([self._selected_code], (255, 107, 69), False)
            else:
                self._single_view.set_selection([])
            name = layers_mod.layer_name(self._layer)
            self._layer_chip.setText('<b style="color:#eafcff">L%d %s</b>' % (self._layer, name))
            self._kb_desc.setText("单层查看 L%d %s · 右侧单选切换图层 · 点击按键查看 5 层动作" % (self._layer, name))
        else:
            self.stack_view.set_bright_layers(self._bright_layers)
            n = len(self._bright_layers)
            if n == layers_mod.LAYER_COUNT:
                chip = "5 层全部点亮"
            elif n == 1:
                i = next(iter(self._bright_layers))
                chip = "L%d %s" % (i, layers_mod.layer_name(i))
            else:
                chip = "点亮 %d/5 层" % n
            self._layer_chip.setText('<b style="color:#eafcff">%s</b>' % chip)
            self._kb_desc.setText("5 层地铁图式叠放 · 右侧勾选显示图层(取消即隐藏) · 点击按键查看 5 层动作")

    def _on_key_clicked(self, code: str):
        self._selected_code = code
        self._apply_layer()
        self._update_detail()

    def _update_detail(self):
        code = self._selected_code
        if not code:
            self._detail_title.setText("未选择按键")
            for i, lbl in enumerate(self._detail_rows):
                lbl.setText("L%d %s：—" % (i, layers_mod.layer_name(i)))
            return
        key = KEYMAP.get(code)
        name = key.main if key and key.main else code
        self._detail_title.setText("按键：%s（%s）" % (name, code))
        actions = layers_mod.key_actions(code)
        for i, lbl in enumerate(self._detail_rows):
            lbl.setText("L%d %s：%s" % (i, layers_mod.layer_name(i), actions[i]))

    # ---------- 设备 ----------
    def set_link(self, link):
        self._link = link
        link.connected_changed.connect(self._on_connected)
        link.light_state.connect(self._on_light_state)
        self._on_connected(link.is_connected())

    def _on_connected(self, connected: bool):
        if connected:
            self._conn_chip.setText('<span style="color:#34d399">●</span> M60 已连接')
            if self._link is not None:
                self._link.request_state()
        else:
            self._conn_chip.setText('<span style="color:#7c8699">●</span> M60 未连接')
            self._state = {}
        self._update_status()

    def _on_light_state(self, state: dict):
        self._state = dict(state)
        self._update_status()

    def _update_status(self):
        connected = self._link is not None and self._link.is_connected()
        info = device_mod.detect()
        mode = int(self._state.get("mode", 0))
        enabled = bool(self._state.get("enabled", True))
        val = int(self._state.get("val", 128))
        mode_name = light_mod.MODE_NAMES.get(mode, "未知") if enabled else "关闭"
        pct = int(round(val / 255.0 * 100)) if enabled and mode != 0 else 0
        if self._view_mode == "single":
            layer_name = "L%d %s" % (self._layer, layers_mod.layer_name(self._layer))
        else:
            bright = sorted(self._bright_layers)
            if len(bright) == layers_mod.LAYER_COUNT:
                layer_name = "5 层叠放"
            elif bright:
                layer_name = " + ".join("L%d" % i for i in bright)
            else:
                layer_name = "—"
        self._status_grid.set_cells([
            ("当前模式", "普通输入", ""),
            ("当前层", layer_name, ""),
            ("LED 背光", "%s · %d%%" % (mode_name, pct) if connected else "—", ""),
            ("连接状态", "USB-C" if connected else "未连接", "稳定" if connected else ""),
        ])
        if connected:
            fw = info.firmware or "未知"
            self._device_label.setText("固件 %s · 端口 %s · 挂载 %s" % (fw, info.port or "—", info.mount))
        else:
            self._device_label.setText("未检测到 M60，请通过 USB-C 连接键盘")

    def handle_key(self, code: str, pressed: bool, repeat: bool = False):
        if pressed:
            self.stack_view.flash_code(code)
            self._single_view.flash_key(code)

    def handle_matrix_key(self, index: int, pressed: int):
        code = MATRIX_TO_CODE.get(index)
        if code and pressed:
            self.stack_view.flash_code(code)
            self._single_view.flash_key(code)

    def reload_data(self):
        self._apply_layer()
        self._update_detail()
        self._update_status()

    def showEvent(self, event):
        self._apply_layer()
        self._update_status()
        super().showEvent(event)
