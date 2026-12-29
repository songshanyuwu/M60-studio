# -*- coding: utf-8 -*-
"""布局总览页(M7):5 层键位映射可视化 + 实时设备状态 + 按键详情。"""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QHBoxLayout,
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
from ..widgets.common import Card, Chip, SegmentedControl, font, make_label, rounded_path
from ..widgets.keyboard import KeyboardWidget
from .stats_page import StatusGrid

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
        self.setFixedHeight(52)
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
            g.setColorAt(0.0, theme.accent_alpha(40))
            g.setColorAt(1.0, theme.accent_alpha(12))
            p.setPen(QPen(theme.accent_alpha(150), 1))
        else:
            g.setColorAt(0.0, theme.soft(14 if hover else 9))
            g.setColorAt(1.0, theme.soft(5 if hover else 3))
            p.setPen(QPen(theme.soft(40 if hover else 19), 1))
        p.fillPath(path, QBrush(g))
        p.drawPath(path)
        p.setFont(font(12.5, QFont.Weight.DemiBold, spacing=0.2))
        p.setPen(QColor(theme.STRONG) if on else QColor(theme.TEXT))
        p.drawText(QRectF(12, 6, self.width() - 24, 20), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   "L%d · %s" % (self._index, self._name))
        p.setFont(font(10))
        p.setPen(QColor(theme.MUTED))
        p.drawText(QRectF(12, 26, self.width() - 24, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self._desc)


class OverviewPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._link = None
        self._layer = 0
        self._selected_code = None
        self._state = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 22, 24, 24)
        root.setSpacing(16)
        root.addWidget(self._build_topbar())

        grid = QHBoxLayout()
        grid.setSpacing(16)
        left = QVBoxLayout()
        left.setSpacing(16)
        left.addWidget(self._build_keyboard_card())
        left.addStretch(1)
        grid.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(16)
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
        self._layer_seg = SegmentedControl([
            ("0", "L0 普通"), ("1", "L1 功能"), ("2", "L2 导航"), ("3", "L3 蓝牙"), ("4", "L4 Shift"),
        ], "0")
        self._layer_seg.changed.connect(self._on_seg_changed)
        hl.addWidget(self._layer_seg)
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
        titles.addWidget(make_label("键位布局", 14, QFont.Weight.DemiBold, spacing=0.2))
        self._kb_desc = make_label("当前显示 L0 · 普通输入 · 点击按键查看各层动作", 11, QFont.Weight.Normal, theme.MUTED)
        titles.addWidget(self._kb_desc)
        hl.addLayout(titles)
        hl.addStretch(1)
        self._layer_chip = Chip('<b style="color:#eafcff">L0 普通输入</b>')
        hl.addWidget(self._layer_chip)
        root.addWidget(head)

        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(22, 20, 22, 4)
        self.keyboard = KeyboardWidget()
        self.keyboard.key_pressed.connect(self._on_key_clicked)
        wl.addWidget(self.keyboard)
        root.addWidget(wrap)

        foot = QWidget()
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(22, 10, 22, 14)
        fl.setSpacing(12)
        fl.addWidget(make_label("青色 = 当前层生效键 · 灰色 = 透明（沿用下层）", 11, QFont.Weight.Normal, theme.MUTED2))
        fl.addStretch(1)
        fl.addWidget(make_label("点击键帽查看 5 层动作", 11, QFont.Weight.Normal, theme.MUTED2))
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
        hl.addWidget(make_label("点击切换查看各层键位定义", 11, QFont.Weight.Normal, theme.MUTED))
        root.addWidget(head)
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(18, 10, 18, 14)
        bl.setSpacing(6)
        self._layer_group = QButtonGroup(self)
        self._layer_group.setExclusive(True)
        self._layer_buttons = []
        for i in range(layers_mod.LAYER_COUNT):
            name = layers_mod.layer_name(i)
            desc = LAYER_DESCS[i] if i < len(LAYER_DESCS) else ""
            btn = LayerButton(i, name, desc)
            self._layer_group.addButton(btn, i)
            self._layer_buttons.append(btn)
            bl.addWidget(btn)
            btn.clicked.connect(lambda checked=False, idx=i: self._on_layer_clicked(idx))
        self._layer_buttons[0].setChecked(True)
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

    # ---------- 图层 ----------
    def _on_seg_changed(self, key: str):
        self._set_layer(int(key))

    def _on_layer_clicked(self, idx: int):
        self._set_layer(idx)

    def _set_layer(self, idx: int):
        if not (0 <= idx < layers_mod.LAYER_COUNT):
            return
        self._layer = idx
        self._layer_seg.set_current(str(idx))
        btn = self._layer_buttons[idx]
        if not btn.isChecked():
            btn.setChecked(True)
        self._apply_layer()
        self._update_detail()

    def _apply_layer(self):
        labels = layers_mod.layer_labels(self._layer)
        active = layers_mod.layer_active_codes(self._layer)
        self.keyboard.set_labels(labels, hide_secondary=True)
        colors = {k.code: (0, 0, 0) for k in ALL_KEYS}
        for code in active:
            colors[code] = (38, 110, 120)
        self.keyboard.set_key_colors(colors)
        if self._selected_code:
            self.keyboard.set_selection([self._selected_code], (255, 107, 69), dim_unselected=False)
        else:
            self.keyboard.set_selection([])
        name = layers_mod.layer_name(self._layer)
        self._layer_chip.setText('<b style="color:#eafcff">L%d %s</b>' % (self._layer, name))
        self._kb_desc.setText("当前显示 L%d · %s · 点击按键查看各层动作" % (self._layer, name))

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
        layer_name = "L%d %s" % (self._layer, layers_mod.layer_name(self._layer))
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
            self.keyboard.flash_key(code)

    def handle_matrix_key(self, index: int, pressed: int):
        code = MATRIX_TO_CODE.get(index)
        if code and pressed:
            self.keyboard.flash_key(code)

    def reload_data(self):
        self._apply_layer()
        self._update_detail()
        self._update_status()

    def showEvent(self, event):
        self._apply_layer()
        self._update_status()
        super().showEvent(event)
