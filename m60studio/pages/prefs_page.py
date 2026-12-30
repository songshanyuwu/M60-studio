# -*- coding: utf-8 -*-
"""偏好设置页(M7):应用偏好、设备连接、数据存储与重置。"""
from __future__ import annotations

import glob
import os
import platform
import sys

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from .. import __version__, theme
from ..core import device as device_mod
from ..core.settings import DEFAULTS, SettingsStore
from ..core.sounds import TYPING_SOUNDS
from ..core.stats import data_root
from ..widgets.common import (Card, Chip, TinyButton, font, make_label,
                              style_checkbox, style_combo)

START_PAGES = [
    ("stats", "打字统计"),
    ("overview", "布局总览"),
    ("light", "灯光与音乐"),
    ("midi", "MIDI 和弦"),
    ("pomodoro", "番茄钟"),
    ("games", "LED 游戏"),
    ("numpad", "数字小键盘层"),
    ("transfer", "导入导出"),
    ("prefs", "偏好设置"),
]


class PrefsPage(QWidget):
    settings_changed = Signal()
    typing_sound_changed = Signal(str)
    reset_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._link = None
        self._settings = SettingsStore()

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 22, 24, 24)
        root.setSpacing(16)
        root.addWidget(self._build_topbar())

        grid = QHBoxLayout()
        grid.setSpacing(16)
        left = QVBoxLayout()
        left.setSpacing(16)
        left.addWidget(self._build_general_card())
        left.addStretch(1)
        grid.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(16)
        right.addWidget(self._build_device_card())
        right.addWidget(self._build_data_card())
        right.addStretch(1)
        grid.addLayout(right, 1)
        root.addLayout(grid, 1)

        self._sync_controls()
        self._update_device()

    # ---------- 构建 ----------
    def _build_topbar(self) -> QWidget:
        bar = QWidget()
        hl = QHBoxLayout(bar)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(12)
        titles = QVBoxLayout()
        titles.setSpacing(5)
        titles.addWidget(make_label("偏好设置", 22, QFont.Weight.DemiBold, spacing=0.2))
        titles.addWidget(make_label(
            "应用偏好、设备连接与数据存储设置",
            12, QFont.Weight.Normal, theme.MUTED,
        ))
        hl.addLayout(titles)
        hl.addStretch(1)
        self._saved_chip = Chip('<span style="color:#34d399">●</span> 已保存')
        hl.addWidget(self._saved_chip)
        return bar

    def _build_general_card(self) -> Card:
        card = Card()
        root = QVBoxLayout(card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        head = QWidget()
        hl = QVBoxLayout(head)
        hl.setContentsMargins(18, 16, 18, 0)
        hl.setSpacing(4)
        hl.addWidget(make_label("常规", 14, QFont.Weight.DemiBold, spacing=0.2))
        hl.addWidget(make_label("启动行为与结束提醒", 11, QFont.Weight.Normal, theme.MUTED))
        root.addWidget(head)
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(18, 12, 18, 16)
        bl.setSpacing(8)
        self._checks = {}
        for key, text in (
            ("auto_connect", "启动时自动连接 M60 设备"),
            ("notify", "番茄钟结束时发送系统通知"),
            ("sound", "番茄钟结束时播放提示音"),
            ("led_alert", "番茄钟结束时键盘灯闪"),
        ):
            cb = QCheckBox(text)
            cb.setFont(font(12))
            style_checkbox(cb)
            cb.toggled.connect(lambda checked, k=key: self._on_check(k, checked))
            bl.addWidget(cb)
            self._checks[key] = cb

        bl.addSpacing(6)
        bl.addWidget(make_label("启动页面", 11.5, QFont.Weight.Normal, theme.SECONDARY))
        self._start_combo = QComboBox()
        self._start_combo.setFont(font(12))
        style_combo(self._start_combo)
        for key, label in START_PAGES:
            self._start_combo.addItem(label, key)
        self._start_combo.currentIndexChanged.connect(self._on_start_page_changed)
        bl.addWidget(self._start_combo)

        bl.addSpacing(4)
        bl.addWidget(make_label("打字敲击音效", 11.5, QFont.Weight.Normal, theme.SECONDARY))
        self._typing_combo = QComboBox()
        self._typing_combo.setFont(font(12))
        style_combo(self._typing_combo)
        for key, label in TYPING_SOUNDS:
            self._typing_combo.addItem(label, key)
        self._typing_combo.currentIndexChanged.connect(self._on_typing_sound_changed)
        bl.addWidget(self._typing_combo)
        root.addWidget(body)
        return card

    def _build_device_card(self) -> Card:
        card = Card()
        root = QVBoxLayout(card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        head = QWidget()
        hl = QVBoxLayout(head)
        hl.setContentsMargins(18, 16, 18, 0)
        hl.setSpacing(4)
        hl.addWidget(make_label("设备连接", 14, QFont.Weight.DemiBold, spacing=0.2))
        hl.addWidget(make_label("M60 串口与 CIRCUITPY 挂载状态", 11, QFont.Weight.Normal, theme.MUTED))
        root.addWidget(head)
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(18, 12, 18, 16)
        bl.setSpacing(8)
        self._device_label = make_label("", 12, QFont.Weight.Normal, theme.SOFT_TEXT)
        self._device_label.setWordWrap(True)
        bl.addWidget(self._device_label)
        row = QHBoxLayout()
        row.setSpacing(8)
        self._connect_btn = TinyButton("立即连接设备")
        self._connect_btn.clicked.connect(self._on_connect_clicked)
        row.addWidget(self._connect_btn)
        row.addStretch(1)
        bl.addLayout(row)
        root.addWidget(body)
        return card

    def _build_data_card(self) -> Card:
        card = Card()
        root = QVBoxLayout(card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        head = QWidget()
        hl = QVBoxLayout(head)
        hl.setContentsMargins(18, 16, 18, 0)
        hl.setSpacing(4)
        hl.addWidget(make_label("数据与关于", 14, QFont.Weight.DemiBold, spacing=0.2))
        hl.addWidget(make_label("本地数据目录、版本信息与重置", 11, QFont.Weight.Normal, theme.MUTED))
        root.addWidget(head)
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(18, 12, 18, 16)
        bl.setSpacing(8)
        path_label = make_label(data_root(), 11, QFont.Weight.Normal, theme.SECONDARY, mono=True)
        path_label.setWordWrap(True)
        bl.addWidget(path_label)
        self._about_label = make_label(
            "M60 Studio %s · Python %s · %s" % (__version__, platform.python_version(), sys.platform),
            11, QFont.Weight.Normal, theme.MUTED,
        )
        self._about_label.setWordWrap(True)
        bl.addWidget(self._about_label)
        row = QHBoxLayout()
        row.setSpacing(8)
        reset_btn = TinyButton("重置所有数据")
        reset_btn.clicked.connect(self._on_reset_clicked)
        row.addWidget(reset_btn)
        row.addStretch(1)
        bl.addLayout(row)
        root.addWidget(body)
        return card

    # ---------- 控件 ----------
    def _sync_controls(self):
        for key, cb in self._checks.items():
            cb.blockSignals(True)
            cb.setChecked(bool(self._settings.get(key, DEFAULTS.get(key, True))))
            cb.blockSignals(False)
        start = self._settings.get("start_page", "stats")
        idx = self._start_combo.findData(start)
        if idx >= 0:
            self._start_combo.blockSignals(True)
            self._start_combo.setCurrentIndex(idx)
            self._start_combo.blockSignals(False)
        sound = self._settings.get("typing_sound", "blue")
        sidx = self._typing_combo.findData(sound)
        if sidx >= 0:
            self._typing_combo.blockSignals(True)
            self._typing_combo.setCurrentIndex(sidx)
            self._typing_combo.blockSignals(False)

    def _on_check(self, key: str, checked: bool):
        self._settings.set(key, bool(checked))
        self._flash_saved()
        self.settings_changed.emit()

    def _on_start_page_changed(self, index: int):
        key = self._start_combo.itemData(index)
        if key:
            self._settings.set("start_page", key)
            self._flash_saved()
            self.settings_changed.emit()

    def _on_typing_sound_changed(self, index: int):
        key = self._typing_combo.itemData(index)
        if key:
            self._settings.set("typing_sound", key)
            self._flash_saved()
            # 立即同步到正在工作的打字统计音效播放器并试听(关闭时不发声)
            self.typing_sound_changed.emit(key)
            self.settings_changed.emit()

    def _flash_saved(self):
        self._saved_chip.setText('<span style="color:#34d399">●</span> 已保存')

    def _on_connect_clicked(self):
        if self._link is not None:
            if not self._link.is_connected():
                self._link.start()
            else:
                self._link.request_state()
        self._update_device()

    def _on_reset_clicked(self):
        answer = QMessageBox.question(
            self,
            "重置所有数据",
            "将删除本机的打字统计、灯光预设、游戏记录、番茄钟配置、数字小键盘层与偏好设置，是否继续？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        root = data_root()
        for path in glob.glob(os.path.join(root, "stats", "*.json")):
            try:
                os.remove(path)
            except OSError:
                pass
        for name in ("light_presets.json", "game_scores.json", "pomodoro.json", "numpad.json", "settings.json"):
            try:
                os.remove(os.path.join(root, name))
            except OSError:
                pass
        try:
            os.remove("/Volumes/CIRCUITPY/numpad.json")
        except OSError:
            pass
        self._settings = SettingsStore()
        self._settings.replace(DEFAULTS)
        self._sync_controls()
        self._update_device()
        self.reset_requested.emit()

    # ---------- 设备 ----------
    def set_link(self, link):
        self._link = link
        link.connected_changed.connect(self._on_connected)
        self._update_device()

    def _on_connected(self, connected: bool):
        self._update_device()

    def _update_device(self):
        info = device_mod.detect()
        connected = self._link is not None and self._link.is_connected()
        lines = [
            "连接状态：%s" % ("已连接" if connected else "未连接"),
            "固件版本：%s" % (info.firmware or "未知"),
            "串口：%s" % (info.port or "未找到"),
            "挂载点：%s" % (info.mount if os.path.isdir(info.mount) else "未挂载"),
        ]
        self._device_label.setText("\n".join(lines))
        self._connect_btn.setText("读取设备状态" if connected else "立即连接设备")

    def reload_data(self):
        self._settings = SettingsStore()
        self._sync_controls()
        self._update_device()

    def showEvent(self, event):
        self._settings.load()
        self._sync_controls()
        self._update_device()
        super().showEvent(event)
