# -*- coding: utf-8 -*-
"""数字小键盘层页(M6):4×4 框选、动作映射、写回 CIRCUITPY、启动后点亮选中键。"""
from __future__ import annotations

import json
import os

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QGridLayout,
    QHBoxLayout,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import theme
from ..core.stats import MATRIX_TO_CODE, data_root
from ..keyboard_layout import ALL_KEYS, KEYMAP, ROWS
from ..widgets.common import (Card, Chip, TinyButton, font, make_label, rounded_path,
                              style_accent_button)
from ..widgets.keyboard import KeyboardWidget
from .stats_page import StatusGrid

CIRCUITPY = "/Volumes/CIRCUITPY"
CODE_TO_POS = {k.code: i for i, k in enumerate(ALL_KEYS)}

ACTIONS = [
    ("KP7", "7"), ("KP8", "8"), ("KP9", "9"),
    ("KP4", "4"), ("KP5", "5"), ("KP6", "6"),
    ("KP1", "1"), ("KP2", "2"), ("KP3", "3"),
    ("KP0", "0"), ("KPPLUS", "+"), ("KPMINUS", "-"),
    ("KPASTERISK", "×"), ("KPSLASH", "÷"), ("KPDOT", "."),
    ("KPENTER", "Enter"), ("KPEQUAL", "="), ("BACKSPACE", "⌫"),
    ("TAB", "Tab"), ("ESC", "Esc"),
]
ACTION_LABELS = dict(ACTIONS)
DEFAULT_POSITIONS = [
    7, 8, 9, 10,
    21, 22, 23, 24,
    35, 36, 37, 38,
    48, 49, 50, 51,
]
DEFAULT_ACTIONS = [
    "KP7", "KP8", "KP9", "KPPLUS",
    "KP4", "KP5", "KP6", "KPMINUS",
    "KP1", "KP2", "KP3", "KPASTERISK",
    "KP0", "KPDOT", "KPENTER", "KPSLASH",
]
COLOR_NUMPAD = (92, 225, 230)


class SelectableKeyboard(KeyboardWidget):
    selection_changed = Signal(list)
    selection_rejected = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._drag_start = None
        self._drag_end = None
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def _row_col(self, key):
        for r, row in enumerate(ROWS):
            for c, k in enumerate(row):
                if k.code == key.code:
                    return r, c
        return 0, 0

    def _block(self, row: int, col: int):
        row = max(0, min(len(ROWS) - 4, row))
        rows = ROWS[row:row + 4]
        max_col = min(len(r) for r in rows) - 4
        col = max(0, min(max_col, col))
        codes = [r[col + j].code for r in rows for j in range(4)]
        return codes, row, col

    def _draft(self, start_key, end_key):
        r0, c0 = self._row_col(start_key)
        r1, c1 = self._row_col(end_key)
        rmin, rmax = min(r0, r1), max(r0, r1)
        cmin, cmax = min(c0, c1), max(c0, c1)
        if rmax - rmin + 1 > 4 or cmax - cmin + 1 > 4:
            return None
        codes, _, _ = self._block(rmin, cmin)
        return codes

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            key = self.key_at(event.position())
            if key is not None:
                self._drag_start = key
                self._drag_end = key
                draft = self._draft(key, key)
                if draft:
                    self.set_selection(draft, COLOR_NUMPAD, dim_unselected=True)
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_start is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            key = self.key_at(event.position())
            if key is not None and key.code != self._drag_end.code:
                self._drag_end = key
                draft = self._draft(self._drag_start, key)
                if draft:
                    self.set_selection(draft, COLOR_NUMPAD, dim_unselected=True)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._drag_start is not None and event.button() == Qt.MouseButton.LeftButton:
            end = self.key_at(event.position()) or self._drag_end or self._drag_start
            draft = self._draft(self._drag_start, end)
            self._drag_start = None
            self._drag_end = None
            if draft:
                self.selection_changed.emit(draft)
            else:
                self.selection_rejected.emit("请框选 4×4 区域（最多 4 行 × 4 列）")
            event.accept()
            return
        super().mouseReleaseEvent(event)


class SlotButton(QAbstractButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._key_text = ""
        self._action_text = ""
        self.setCheckable(True)
        self.setFixedHeight(46)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_slot(self, key_text: str, action_text: str):
        self._key_text = key_text
        self._action_text = action_text
        self.update()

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
            g.setColorAt(0.0, theme.accent_alpha(46))
            g.setColorAt(1.0, theme.accent_alpha(14))
            p.setPen(QPen(theme.accent_alpha(170), 1))
        else:
            g.setColorAt(0.0, theme.soft(14 if hover else 9))
            g.setColorAt(1.0, theme.soft(5 if hover else 3))
            p.setPen(QPen(theme.soft(40 if hover else 19), 1))
        p.fillPath(path, QBrush(g))
        p.drawPath(path)
        p.setFont(font(9.5))
        p.setPen(QColor(theme.MUTED))
        p.drawText(QPointF(8, 13), self._key_text)
        p.setFont(font(14, QFont.Weight.DemiBold, spacing=-0.2))
        p.setPen(QColor(theme.STRONG) if on else QColor(theme.TEXT))
        p.drawText(QRectF(4, 16, self.width() - 8, 26), Qt.AlignmentFlag.AlignCenter, self._action_text)


class ToggleButton(QPushButton):
    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFont(font(12, QFont.Weight.DemiBold))
        style_accent_button(self, padding="8px 16px")


class NumpadPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._link = None
        self._positions = list(DEFAULT_POSITIONS)
        self._actions = list(DEFAULT_ACTIONS)
        self._active = False
        self._selected_slot = 0
        self._wrote_circuitpy = False
        self._resync_pending = False
        self._config_path = os.path.join(data_root(), "numpad.json")
        self._load_config()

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
        self._map_card = self._build_map_card()
        self._map_card.setFixedWidth(318)
        right.addWidget(self._map_card)
        self._status_card = self._build_status_card()
        self._status_card.setFixedWidth(318)
        right.addWidget(self._status_card)
        right.addStretch(1)
        grid.addLayout(right)
        root.addLayout(grid, 1)

        self._sync_slots()
        self._apply_preview()
        self._update_status()

    # ---------- 配置 ----------
    def _load_config(self):
        data = None
        for path in (self._config_path, os.path.join(CIRCUITPY, "numpad.json")):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict):
                    data = loaded
                    break
            except (OSError, ValueError):
                continue
        if not data:
            return
        positions = data.get("positions")
        actions = data.get("actions")
        if isinstance(positions, list) and isinstance(actions, list) and len(positions) == len(actions) and positions:
            clean_pos = []
            clean_act = []
            for pos, act in zip(positions, actions):
                try:
                    pos = int(pos)
                except (TypeError, ValueError):
                    continue
                if 0 <= pos < len(ALL_KEYS) and act in ACTION_LABELS:
                    clean_pos.append(pos)
                    clean_act.append(act)
            if len(clean_pos) == 16:
                self._positions = clean_pos
                self._actions = clean_act

    def _payload(self) -> dict:
        return {"positions": list(self._positions), "actions": list(self._actions)}

    def _save_config(self, write_device: bool = True, write_circuitpy: bool = False):
        payload = self._payload()
        try:
            os.makedirs(os.path.dirname(self._config_path), exist_ok=True)
            with open(self._config_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=1)
        except OSError:
            pass
        wrote_circuitpy = False
        if write_circuitpy and os.path.isdir(CIRCUITPY):
            try:
                with open(os.path.join(CIRCUITPY, "numpad.json"), "w", encoding="utf-8") as f:
                    json.dump(payload, f, ensure_ascii=False, indent=1)
                wrote_circuitpy = True
            except OSError:
                wrote_circuitpy = False
        self._wrote_circuitpy = wrote_circuitpy
        if write_device:
            self._send_config_to_device()
        if wrote_circuitpy:
            self._schedule_resync()
        self._update_status()

    def _schedule_resync(self):
        if self._link is not None and self._link.is_connected():
            self._resync_pending = True
            QTimer.singleShot(5000, self._resync_fallback)

    def _resync_fallback(self):
        if self._resync_pending:
            self._resync_after_reload()

    def _resync_after_reload(self):
        self._resync_pending = False
        if self._link is None or not self._link.is_connected():
            return
        self._send_config_to_device()
        if self._active:
            self._link.send("L numpad on")

    def _on_line(self, line: str):
        if line.startswith("READY M60Studio") and self._resync_pending:
            self._resync_after_reload()

    def _send_config_to_device(self):
        if self._link is None or not self._link.is_connected():
            return
        parts = ["L numpad set", str(len(self._positions))]
        for pos, act in zip(self._positions, self._actions):
            parts += [str(pos), act]
        self._link.send(" ".join(parts))

    def reload_data(self):
        self._positions = list(DEFAULT_POSITIONS)
        self._actions = list(DEFAULT_ACTIONS)
        self._load_config()
        self._sync_slots()
        self._apply_preview()
        self._send_config_to_device()
        self._schedule_resync()

    # ---------- 构建 ----------
    def _build_topbar(self) -> QWidget:
        bar = QWidget()
        hl = QHBoxLayout(bar)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(12)
        titles = QVBoxLayout()
        titles.setSpacing(5)
        titles.addWidget(make_label("数字小键盘层", 22, QFont.Weight.DemiBold, spacing=0.2))
        titles.addWidget(make_label(
            "在键盘示意图中框选 4×4 区域 · 为每个键分配数字或运算符 · 启动后自动点亮背光",
            12, QFont.Weight.Normal, theme.MUTED,
        ))
        hl.addLayout(titles)
        hl.addStretch(1)
        self._status_chip = Chip('<span style="color:#7c8699">●</span> 未启动')
        hl.addWidget(self._status_chip)
        self._toggle_btn = ToggleButton("启动数字小键盘层")
        self._toggle_btn.clicked.connect(self._toggle_active)
        hl.addWidget(self._toggle_btn)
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
        titles.addWidget(make_label("框选 4×4 区域", 14, QFont.Weight.DemiBold, spacing=0.2))
        titles.addWidget(make_label(
            "在键盘示意图上拖动框选 4×4 区域，或点击任意键快速定位",
            11, QFont.Weight.Normal, theme.MUTED,
        ))
        hl.addLayout(titles)
        hl.addStretch(1)
        self._region_chip = Chip('<b style="color:#eafcff">已选 16 键</b>')
        hl.addWidget(self._region_chip)
        root.addWidget(head)

        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(22, 20, 22, 4)
        self.keyboard = SelectableKeyboard()
        self.keyboard.selection_changed.connect(self._on_selection_changed)
        self.keyboard.selection_rejected.connect(self._on_selection_rejected)
        wl.addWidget(self.keyboard)
        root.addWidget(wrap)

        foot = QWidget()
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(22, 10, 22, 14)
        fl.setSpacing(12)
        self._hint_label = make_label("拖动框选 4×4 区域；启动后选中键会点亮青色背光", 11, QFont.Weight.Normal, theme.MUTED2)
        fl.addWidget(self._hint_label)
        fl.addStretch(1)
        fl.addWidget(make_label("固件层 Layer 5 · 其余按键保持原功能", 11, QFont.Weight.Normal, theme.MUTED2))
        root.addWidget(foot)
        return card

    def _build_map_card(self) -> Card:
        card = Card()
        root = QVBoxLayout(card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        head = QWidget()
        hl = QVBoxLayout(head)
        hl.setContentsMargins(18, 14, 18, 0)
        hl.setSpacing(3)
        hl.addWidget(make_label("键位映射", 14, QFont.Weight.DemiBold, spacing=0.2))
        hl.addWidget(make_label("点击槽位，再从下方选择动作", 11, QFont.Weight.Normal, theme.MUTED))
        root.addWidget(head)

        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(18, 10, 18, 12)
        bl.setSpacing(8)
        self._slot_group = QButtonGroup(self)
        self._slot_group.setExclusive(True)
        self._slot_buttons = []
        slot_grid = QGridLayout()
        slot_grid.setHorizontalSpacing(6)
        slot_grid.setVerticalSpacing(6)
        for i in range(16):
            btn = SlotButton()
            self._slot_group.addButton(btn, i)
            self._slot_buttons.append(btn)
            slot_grid.addWidget(btn, i // 4, i % 4)
            btn.clicked.connect(lambda checked=False, idx=i: self._on_slot_clicked(idx))
        bl.addLayout(slot_grid)

        bl.addWidget(make_label("动作", 11, QFont.Weight.Normal, theme.MUTED))
        palette = QGridLayout()
        palette.setHorizontalSpacing(6)
        palette.setVerticalSpacing(6)
        for i, (name, label) in enumerate(ACTIONS):
            btn = TinyButton(label)
            btn.setFixedHeight(28)
            btn.clicked.connect(lambda checked=False, n=name: self._on_action_clicked(n))
            palette.addWidget(btn, i // 4, i % 4)
        bl.addLayout(palette)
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
        hl.addWidget(make_label("层状态", 14, QFont.Weight.DemiBold, spacing=0.2))
        hl.addWidget(make_label("配置会写回 CIRCUITPY/numpad.json", 11, QFont.Weight.Normal, theme.MUTED))
        root.addWidget(head)
        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(16, 10, 16, 14)
        wl.setSpacing(10)
        self._status_grid = StatusGrid([
            ("当前层", "数字小键盘层", ""),
            ("状态", "未启动", ""),
            ("区域", "第 1-4 行", ""),
            ("配置", "仅本地", ""),
        ])
        wl.addWidget(self._status_grid)
        row = QHBoxLayout()
        row.setSpacing(8)
        save_btn = TinyButton("保存并写回 CIRCUITPY")
        save_btn.clicked.connect(self._on_save_clicked)
        row.addWidget(save_btn)
        reset_btn = TinyButton("恢复默认")
        reset_btn.clicked.connect(self._on_reset_clicked)
        row.addWidget(reset_btn)
        row.addStretch(1)
        wl.addLayout(row)
        root.addWidget(wrap)
        return card

    # ---------- 交互 ----------
    def _row_of_pos(self, pos: int) -> int:
        start = 0
        for r, row in enumerate(ROWS):
            if start <= pos < start + len(row):
                return r
            start += len(row)
        return 0

    def _selected_codes(self):
        return [ALL_KEYS[pos].code for pos in self._positions if 0 <= pos < len(ALL_KEYS)]

    def _sync_slots(self):
        for i, btn in enumerate(self._slot_buttons):
            if i < len(self._positions):
                key = ALL_KEYS[self._positions[i]]
                key_text = key.main or key.code
                action_text = ACTION_LABELS.get(self._actions[i], self._actions[i])
                btn.set_slot(key_text, action_text)
            else:
                btn.set_slot("", "—")
            btn.setChecked(i == self._selected_slot)

    def _on_slot_clicked(self, idx: int):
        self._selected_slot = idx
        self._sync_slots()

    def _on_action_clicked(self, name: str):
        if 0 <= self._selected_slot < len(self._actions):
            self._actions[self._selected_slot] = name
            self._sync_slots()
            self._apply_preview()
            self._save_config(write_device=True)
            self._hint_label.setText("已为 %s 分配 %s" % (
                ALL_KEYS[self._positions[self._selected_slot]].main, ACTION_LABELS.get(name, name),
            ))

    def _on_selection_changed(self, codes):
        positions = [CODE_TO_POS[c] for c in codes if c in CODE_TO_POS]
        if len(positions) != 16:
            return
        self._positions = positions
        self._selected_slot = 0
        self._sync_slots()
        self._apply_preview()
        self._save_config(write_device=True)
        self._hint_label.setText("已框选 4×4 区域 · 16 键")

    def _on_selection_rejected(self, message: str):
        self._hint_label.setText(message)
        self._apply_preview()

    def _apply_preview(self):
        codes = self._selected_codes()
        labels = {}
        for code, act in zip(codes, self._actions):
            labels[code] = ACTION_LABELS.get(act, act)
        self.keyboard.set_labels(labels)
        if self._active:
            all_colors = {k.code: (0, 0, 0) for k in ALL_KEYS}
            for code in codes:
                all_colors[code] = COLOR_NUMPAD
            self.keyboard.set_key_colors(all_colors)
            self.keyboard.set_selection(codes, COLOR_NUMPAD, dim_unselected=False)
        else:
            self.keyboard.clear_key_colors()
            self.keyboard.set_selection(codes, COLOR_NUMPAD, dim_unselected=True)

    def _toggle_active(self):
        if self._active:
            self._active = False
            if self._link is not None and self._link.is_connected():
                self._link.send("L numpad off")
            self._hint_label.setText("已关闭数字小键盘层，键盘恢复原灯效")
        else:
            self._active = True
            if self._link is not None and self._link.is_connected():
                self._send_config_to_device()
                self._link.send("L numpad on")
            self._hint_label.setText("数字小键盘层已启动，选中键已点亮")
        self._apply_preview()
        self._update_status()

    def _on_save_clicked(self):
        self._save_config(write_device=True, write_circuitpy=True)
        if getattr(self, "_wrote_circuitpy", False):
            self._hint_label.setText("已保存并写回 CIRCUITPY/numpad.json")
        else:
            self._hint_label.setText("已保存到本地（未检测到 CIRCUITPY）")

    def _on_reset_clicked(self):
        self._positions = list(DEFAULT_POSITIONS)
        self._actions = list(DEFAULT_ACTIONS)
        self._selected_slot = 0
        self._sync_slots()
        self._apply_preview()
        self._save_config(write_device=True)
        self._hint_label.setText("已恢复默认 4×4 数字布局（本地与键盘已更新）")

    def _update_status(self):
        if self._active:
            self._status_chip.setText('<span style="color:#5ce1e6">●</span> 已启动')
            self._toggle_btn.setText("关闭数字小键盘层")
        else:
            self._status_chip.setText('<span style="color:#7c8699">●</span> 未启动')
            self._toggle_btn.setText("启动数字小键盘层")
        rows = sorted({self._row_of_pos(pos) for pos in self._positions})
        region = "第 %d-%d 行" % (rows[0] + 1, rows[-1] + 1) if rows else "—"
        config_text = "已写回 CIRCUITPY" if getattr(self, "_wrote_circuitpy", False) else "仅本地"
        self._status_grid.set_cells([
            ("当前层", "数字小键盘层", ""),
            ("状态", "已启动" if self._active else "未启动", ""),
            ("区域", region, ""),
            ("配置", config_text, ""),
        ])
        self._region_chip.setText('<b style="color:#eafcff">%d 键</b>' % len(self._positions))

    # ---------- 设备 ----------
    def set_link(self, link):
        self._link = link
        link.connected_changed.connect(self._on_connected)
        link.line_received.connect(self._on_line)
        if link.is_connected():
            self._on_connected(True)

    def _on_connected(self, connected: bool):
        if connected:
            self._send_config_to_device()
            if self._active and self._link is not None:
                self._link.send("L numpad on")
        self._update_status()

    def handle_key(self, code: str, pressed: bool, repeat: bool = False):
        if pressed:
            self.keyboard.flash_key(code)

    def handle_matrix_key(self, index: int, pressed: int):
        code = MATRIX_TO_CODE.get(index)
        if code and pressed:
            self.keyboard.flash_key(code)

    # ---------- 生命周期 ----------
    def on_leave(self):
        if self._active:
            self._active = False
            if self._link is not None and self._link.is_connected():
                self._link.send("L numpad off")
            self._apply_preview()
            self._update_status()

    def showEvent(self, event):
        self._apply_preview()
        self._update_status()
        super().showEvent(event)

    def shutdown(self):
        if self._active:
            self._active = False
            if self._link is not None and self._link.is_connected():
                self._link.send("L numpad off")
        self._save_config(write_device=False)
