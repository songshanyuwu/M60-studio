# -*- coding: utf-8 -*-
"""灯光与音乐页(M2):12 种固件灯效控制、实时预览、自定义预设、节拍律动预览。"""
from __future__ import annotations

import json
import math
import os
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import theme
from ..core import audio as audio_mod
from ..core import light as light_mod
from ..core.stats import data_root
from ..keyboard_layout import ALL_KEYS
from ..widgets.common import (Card, Chip, LinkLabel, TinyButton, font, make_label,
                              style_combo, style_soft_accent_button)
from ..widgets.keyboard import KeyboardWidget
from ..widgets.light_card import (
    PRESETS,
    SWATCH_COLORS,
    AlbumArt,
    ColorSwatch,
    EqBars,
    GradientSlider,
    PresetButton,
)
from .stats_page import StatusGrid

SWATCH_HUES = {
    theme.ACCENT: 186,
    theme.ACCENT2: 255,
    theme.WARM: 12,
    theme.GREEN: 158,
    "#f472b6": 330,
    "#fbbf24": 43,
}


class TogglePill(QPushButton):
    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFont(font(11))
        style_soft_accent_button(self)


class LightPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._link = None
        self._mode = 7
        self._enabled = True
        self._hue = 0
        self._sat = 255
        self._val = 128
        self._speed = 40
        self._phase = 0.0
        self._music_on = False
        self._music_phase = 0.0
        self._music_counter = 0
        self._audio = audio_mod.AudioReactive(self)
        self._audio_on = False
        self._audio_level = 0.0
        self._audio_low = 0.0
        self._audio_high = 0.0
        self._audio_device_id = None
        self._audio_counter = 0
        self._audio.level_changed.connect(self._on_audio_level)
        self._audio.error.connect(self._on_audio_error)
        self._syncing = False
        self._sync_pending = None
        self._sync_started = 0.0
        self._last_sync_ms = None
        self._sync_timeout_ms = 1500
        self._presets_path = os.path.join(data_root(), "light_presets.json")
        self._saved = self._load_presets()

        self._sync_timer = QTimer(self)
        self._sync_timer.setSingleShot(True)
        self._sync_timer.timeout.connect(self._on_sync_timeout)

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick_preview)
        self._timer.start()

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 22, 24, 24)
        root.setSpacing(16)
        root.addWidget(self._build_topbar())

        grid = QHBoxLayout()
        grid.setSpacing(16)
        left = QVBoxLayout()
        left.setSpacing(16)
        left.addWidget(self._build_preview_card())
        left.addWidget(self._build_music_card())
        left.addStretch(1)
        grid.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(16)
        self._control_card = self._build_control_card()
        self._control_card.setFixedWidth(318)
        right.addWidget(self._control_card)
        self._status_card = self._build_status_card()
        self._status_card.setFixedWidth(318)
        right.addWidget(self._status_card)
        right.addStretch(1)
        grid.addLayout(right)
        root.addLayout(grid, 1)

        self._refresh_audio_devices()
        self._apply_preview()
        self._update_labels()

    # ---------- 构建 ----------
    def _build_topbar(self) -> QWidget:
        bar = QWidget()
        hl = QHBoxLayout(bar)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(12)
        titles = QVBoxLayout()
        titles.setSpacing(5)
        titles.addWidget(make_label("灯光与音乐", 22, QFont.Weight.DemiBold, spacing=0.2))
        titles.addWidget(make_label(
            "12 种固件灯效 · 实时下发到 M60 · 支持自定义预设保存与切换",
            12, QFont.Weight.Normal, theme.MUTED,
        ))
        hl.addLayout(titles)
        hl.addStretch(1)
        self._conn_chip = Chip('<span style="color:#7c8699">●</span> M60 未连接')
        hl.addWidget(self._conn_chip)
        self._read_btn = TinyButton("读取键盘状态")
        self._read_btn.clicked.connect(self._on_read_state)
        hl.addWidget(self._read_btn)
        return bar

    def _build_preview_card(self) -> Card:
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
        titles.addWidget(make_label("灯效预览", 14, QFont.Weight.DemiBold, spacing=0.2))
        titles.addWidget(make_label(
            "与键盘固件同款算法 · 实时预览当前灯效",
            11, QFont.Weight.Normal, theme.MUTED,
        ))
        hl.addLayout(titles)
        hl.addStretch(1)
        self._mode_chip = Chip('<b style="color:#eafcff">中心扩散</b>')
        hl.addWidget(self._mode_chip)
        root.addWidget(head)

        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(22, 20, 22, 6)
        self.keyboard = KeyboardWidget()
        wl.addWidget(self.keyboard)
        root.addWidget(wrap)

        foot = QWidget()
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(22, 12, 22, 14)
        fl.setSpacing(12)
        self._preview_label = make_label("", 11, QFont.Weight.Normal, theme.MUTED2)
        fl.addWidget(self._preview_label)
        fl.addStretch(1)
        fl.addWidget(make_label("点击右侧预设或调节参数，立即同步到键盘", 11, QFont.Weight.Normal, theme.MUTED2))
        root.addWidget(foot)
        return card

    def _build_music_card(self) -> Card:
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
        titles.addWidget(make_label("音乐律动", 14, QFont.Weight.DemiBold, spacing=0.2))
        titles.addWidget(make_label(
            "VU 呼吸 / 波浪 · 按节拍调制键盘亮度",
            11, QFont.Weight.Normal, theme.MUTED,
        ))
        hl.addLayout(titles)
        hl.addStretch(1)
        self._music_chip = Chip('<span style="color:#7c8699">●</span> 未开启')
        hl.addWidget(self._music_chip)
        root.addWidget(head)

        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(18, 14, 18, 14)
        bl.setSpacing(10)
        top = QHBoxLayout()
        top.setSpacing(12)
        top.addWidget(AlbumArt())
        info = QVBoxLayout()
        info.setSpacing(3)
        info.addWidget(make_label("Weightless", 13, QFont.Weight.DemiBold, spacing=0.2))
        info.addWidget(make_label("Marconi Union · 音乐律动", 11, QFont.Weight.Normal, theme.MUTED))
        top.addLayout(info)
        top.addStretch(1)
        top.addWidget(EqBars())
        self._music_btn = TogglePill("节拍律动")
        self._music_btn.toggled.connect(self._on_music_toggled)
        top.addWidget(self._music_btn)
        bl.addLayout(top)

        audio_row = QHBoxLayout()
        audio_row.setSpacing(8)
        audio_row.addWidget(make_label("音频输入", 11, QFont.Weight.Normal, theme.SECONDARY))
        self._audio_combo = QComboBox()
        self._audio_combo.setFont(font(11))
        style_combo(self._audio_combo)
        self._audio_combo.setMinimumWidth(150)
        self._audio_combo.currentIndexChanged.connect(self._on_audio_device_changed)
        audio_row.addWidget(self._audio_combo, 1)
        self._audio_btn = TogglePill("开启音频律动")
        self._audio_btn.toggled.connect(self._on_audio_toggled)
        audio_row.addWidget(self._audio_btn)
        bl.addLayout(audio_row)
        self._audio_label = make_label("", 10.5, QFont.Weight.Normal, theme.MUTED2)
        self._audio_label.setWordWrap(True)
        bl.addWidget(self._audio_label)
        root.addWidget(body)
        return card

    def _build_control_card(self) -> Card:
        card = Card()
        root = QVBoxLayout(card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        head = QWidget()
        hl = QVBoxLayout(head)
        hl.setContentsMargins(18, 14, 18, 0)
        hl.setSpacing(3)
        hl.addWidget(make_label("灯效控制", 14, QFont.Weight.DemiBold, spacing=0.2))
        hl.addWidget(make_label("选择预设或微调参数", 11, QFont.Weight.Normal, theme.MUTED))
        root.addWidget(head)

        grid_wrap = QWidget()
        gl = QGridLayout(grid_wrap)
        gl.setContentsMargins(18, 10, 18, 4)
        gl.setHorizontalSpacing(8)
        gl.setVerticalSpacing(6)
        self._preset_group = QButtonGroup(self)
        self._preset_group.setExclusive(True)
        self._preset_buttons = {}
        for i, (name, _) in enumerate(PRESETS):
            btn = PresetButton(name, i)
            self._preset_group.addButton(btn, i)
            self._preset_buttons[i] = btn
            gl.addWidget(btn, i // 4, i % 4)
            if i == self._mode:
                btn.setChecked(True)
        self._preset_group.idClicked.connect(self._on_mode_clicked)
        root.addWidget(grid_wrap)

        sw_wrap = QWidget()
        sl = QHBoxLayout(sw_wrap)
        sl.setContentsMargins(18, 6, 18, 0)
        sl.setSpacing(7)
        sl.addWidget(make_label("主色", 11, QFont.Weight.Normal, theme.MUTED))
        sl.addSpacing(2)
        self._color_group = QButtonGroup(self)
        self._color_group.setExclusive(True)
        self._swatches = []
        for i, color in enumerate(SWATCH_COLORS):
            sw = ColorSwatch(color)
            self._color_group.addButton(sw, i)
            self._swatches.append(sw)
            sl.addWidget(sw)
            if i == 0:
                sw.setChecked(True)
        self._color_group.idClicked.connect(self._on_swatch_clicked)
        sl.addStretch(1)
        root.addWidget(sw_wrap)

        self._bright_slider = self._add_slider(root, "亮度", 10, 100, 50, "fill", theme.ACCENT, "%")
        self._sat_slider = self._add_slider(root, "饱和度", 0, 100, 100, "fill", theme.ACCENT2, "%")
        self._hue_slider = self._add_slider(root, "色相", 0, 360, 0, "hue", theme.ACCENT, "°")
        self._speed_slider = self._add_slider(root, "速度", 10, 100, 40, "fill", theme.ACCENT2, "x")
        self._bright_slider.valueChanged.connect(self._on_brightness)
        self._sat_slider.valueChanged.connect(self._on_sat)
        self._hue_slider.valueChanged.connect(self._on_hue)
        self._speed_slider.valueChanged.connect(self._on_speed)

        foot = QWidget()
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(18, 10, 18, 8)
        save_btn = TinyButton("保存为我的预设")
        save_btn.clicked.connect(self._on_save_preset)
        fl.addWidget(save_btn)
        fl.addStretch(1)
        self._sync_btn = TinyButton("同步到键盘 →")
        self._sync_btn.setObjectName("syncButton")
        self._sync_btn.setToolTip("将当前灯效模式、亮度、色相、饱和度完整写入 M60 并等待键盘确认")
        self._sync_btn.clicked.connect(self._on_sync_clicked)
        fl.addWidget(self._sync_btn)
        root.addWidget(foot)

        saved_wrap = QWidget()
        self._saved_layout = QVBoxLayout(saved_wrap)
        self._saved_layout.setContentsMargins(18, 0, 18, 14)
        self._saved_layout.setSpacing(6)
        self._saved_header = make_label("我的预设", 11, QFont.Weight.Normal, theme.MUTED)
        self._saved_layout.addWidget(self._saved_header)
        self._saved_grid = QGridLayout()
        self._saved_grid.setHorizontalSpacing(6)
        self._saved_grid.setVerticalSpacing(6)
        self._saved_layout.addLayout(self._saved_grid)
        root.addWidget(saved_wrap)
        self._rebuild_saved()
        return card

    def _add_slider(self, root, label, minimum, maximum, value, kind, accent, unit):
        row = QWidget()
        rl = QHBoxLayout(row)
        rl.setContentsMargins(18, 6, 18, 0)
        rl.setSpacing(10)
        lbl = make_label(label, 11.5, QFont.Weight.Normal, theme.SECONDARY)
        lbl.setFixedWidth(44)
        rl.addWidget(lbl)
        slider = GradientSlider(minimum, maximum, value, kind, accent)
        rl.addWidget(slider, 1)
        out = make_label("", 10.5, QFont.Weight.Normal, theme.SOFT_TEXT, mono=True)
        out.setFixedWidth(46)
        out.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        rl.addWidget(out)

        def fmt(v):
            if unit == "%":
                return "%d%%" % v
            if unit == "x":
                return "%.1fx" % (v / 100.0 * 1.4)
            return "%d°" % v

        out.setText(fmt(value))
        slider.valueChanged.connect(lambda v: out.setText(fmt(v)))
        root.addWidget(row)
        return slider

    def _build_status_card(self) -> Card:
        card = Card()
        root = QVBoxLayout(card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        head = QWidget()
        hl = QVBoxLayout(head)
        hl.setContentsMargins(18, 16, 18, 0)
        hl.setSpacing(4)
        hl.addWidget(make_label("键盘状态", 14, QFont.Weight.DemiBold, spacing=0.2))
        hl.addWidget(make_label("来自 M60 的当前灯效参数", 11, QFont.Weight.Normal, theme.MUTED))
        root.addWidget(head)
        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(16, 12, 16, 12)
        self._status_grid = StatusGrid([
            ("当前灯效", "中心扩散", ""),
            ("背光开关", "开启", ""),
            ("亮度", "50%", ""),
            ("色相 / 饱和", "0° · 100%", ""),
        ])
        wl.addWidget(self._status_grid)
        root.addWidget(wrap)
        return card

    # ---------- 设备连接 ----------
    def set_link(self, link):
        self._link = link
        link.connected_changed.connect(self._on_connected)
        link.light_state.connect(self._on_light_state)
        link.line_received.connect(self._on_line)
        self._on_connected(link.is_connected())

    def _on_connected(self, connected: bool):
        if connected:
            self._conn_chip.setText('<span style="color:#34d399">●</span> M60 已连接')
            if self._link is not None:
                self._link.request_state()
        else:
            self._conn_chip.setText('<span style="color:#7c8699">●</span> M60 未连接')
            if self._sync_pending is not None:
                self._finish_sync(False, "同步中断：键盘连接已断开")

    def _on_line(self, line: str):
        if line.startswith("ERR"):
            if self._sync_pending is not None:
                self._finish_sync(False, "同步失败：键盘返回错误 %s" % line)
            else:
                self._preview_label.setText("键盘返回错误: %s" % line)

    def _on_read_state(self):
        if self._link is None or not self._link.is_connected():
            self._preview_label.setText("键盘未连接，无法读取状态")
            return
        self._link.request_state()
        self._preview_label.setText("已请求键盘状态…")

    # ---------- 灯效同步(带确认与状态反馈) ----------
    def _cancel_sync_pending(self):
        if self._sync_pending is None:
            return
        self._sync_timer.stop()
        self._sync_pending = None
        self._sync_btn.setEnabled(True)
        self._sync_btn.setText("同步到键盘 →")

    def _finish_sync(self, success: bool, message: str):
        self._sync_timer.stop()
        self._sync_pending = None
        self._sync_btn.setEnabled(True)
        self._sync_btn.setText("同步到键盘 →")
        self._preview_label.setText(message)

    def _on_sync_timeout(self):
        if self._sync_pending is not None:
            self._finish_sync(False, "同步超时：键盘未确认灯效参数，请检查连接后重试")

    @staticmethod
    def _sync_state_matches(state: dict, expected: dict) -> bool:
        try:
            return (
                int(state.get("mode", -1)) == expected["mode"]
                and bool(state.get("enabled", False)) == expected["enabled"]
                and (int(state.get("hue", -1)) & 0xFF) == expected["hue"]
                and int(state.get("sat", -1)) == expected["sat"]
                and int(state.get("val", -1)) == expected["val"]
            )
        except (TypeError, ValueError):
            return False

    def _on_sync_clicked(self):
        if self._sync_pending is not None:
            return
        link = self._link
        if link is None or not link.is_connected():
            self._preview_label.setText("键盘未连接，无法同步")
            return
        expected = {
            "mode": int(self._mode),
            "enabled": True,
            "hue": int(self._hue) & 0xFF,
            "sat": max(0, min(255, int(self._sat))),
            "val": max(1, min(255, int(self._val))),
        }
        self._sync_pending = expected
        self._sync_started = time.monotonic()
        self._sync_btn.setEnabled(False)
        self._sync_btn.setText("同步中…")
        self._preview_label.setText("正在同步灯效到键盘…")
        self._sync_timer.start(self._sync_timeout_ms)
        try:
            ok_mode = link.set_mode(expected["mode"])
            ok_bright = link.set_brightness(expected["val"])
            ok_hue = link.set_hue(expected["hue"])
            ok_sat = link.set_sat(expected["sat"])
            ok_state = link.request_state()
        except Exception as exc:  # noqa: BLE001
            self._finish_sync(False, "同步失败：%s" % exc)
            return
        if not (ok_mode and ok_bright and ok_hue and ok_sat and ok_state):
            self._finish_sync(False, "同步失败：串口写入失败，请检查 M60 连接")

    def _apply_state_to_controls(self, state: dict):
        self._syncing = True
        try:
            self._mode = int(state.get("mode", 0))
            self._enabled = bool(state.get("enabled", True))
            self._hue = int(state.get("hue", 0)) & 0xFF
            self._sat = int(state.get("sat", 255))
            self._val = int(state.get("val", 128))
            btn = self._preset_buttons.get(self._mode)
            if btn is not None:
                btn.setChecked(True)
            self._bright_slider.set_value(int(round(self._val / 255.0 * 100)))
            self._sat_slider.set_value(int(round(self._sat / 255.0 * 100)))
            self._hue_slider.set_value(light_mod.hue_byte_to_deg(self._hue))
        finally:
            self._syncing = False

    def _on_light_state(self, state: dict):
        if self._sync_pending is not None:
            if not self._sync_state_matches(state, self._sync_pending):
                # 收到同步前遗留/中途的旧状态:忽略,不能覆盖用户待同步的参数
                return
            self._apply_state_to_controls(state)
            self._update_labels()
            self._apply_preview()
            elapsed = max(0, int(round((time.monotonic() - self._sync_started) * 1000)))
            self._last_sync_ms = elapsed
            name = light_mod.MODE_NAMES.get(self._mode, "未知")
            self._finish_sync(
                True,
                "已同步到键盘 ✓ %s · 亮度 %d%% · 色相 %d° · 饱和 %d%% · %dms" % (
                    name,
                    int(round(self._val / 255.0 * 100)),
                    light_mod.hue_byte_to_deg(self._hue),
                    int(round(self._sat / 255.0 * 100)),
                    elapsed,
                ),
            )
            return
        self._apply_state_to_controls(state)
        self._update_labels()
        self._apply_preview()

    def on_app_active(self, active: bool):
        """App 回到前台时重新拉取键盘灯效状态,避免后台期间状态陈旧。"""
        if (active and self._link is not None and self._link.is_connected()
                and self._sync_pending is None):
            self._link.request_state()

    # ---------- 控件回调 ----------
    def _on_mode_clicked(self, mode: int):
        if not self._syncing:
            self._cancel_sync_pending()
        self._mode = mode
        self._enabled = True
        if self._link is not None and self._link.is_connected() and not self._syncing:
            self._link.set_mode(mode)
        self._update_labels()
        self._apply_preview()

    def _on_brightness(self, percent: int):
        if not self._syncing:
            self._cancel_sync_pending()
        val = max(1, min(255, int(round(percent / 100.0 * 255))))
        self._val = val
        if self._link is not None and self._link.is_connected() and not self._syncing:
            self._link.set_brightness(val)
        self._update_labels()
        self._apply_preview()

    def _on_sat(self, percent: int):
        if not self._syncing:
            self._cancel_sync_pending()
        sat = max(0, min(255, int(round(percent / 100.0 * 255))))
        self._sat = sat
        if self._link is not None and self._link.is_connected() and not self._syncing:
            self._link.set_sat(sat)
        self._update_labels()
        self._apply_preview()

    def _on_hue(self, deg: int):
        if not self._syncing:
            self._cancel_sync_pending()
        hue = light_mod.hue_deg_to_byte(deg)
        self._hue = hue
        if self._link is not None and self._link.is_connected() and not self._syncing:
            self._link.set_hue(hue)
        self._update_labels()
        self._apply_preview()

    def _on_speed(self, value: int):
        self._speed = value

    def _on_swatch_clicked(self, idx: int):
        color = SWATCH_COLORS[idx]
        deg = SWATCH_HUES.get(color, 0)
        self._hue_slider.set_value(deg)
        self._sat_slider.set_value(100)

    def _update_music_chip(self):
        if self._audio_on:
            self._music_chip.setText('<span style="color:#5ce1e6">●</span> 音频律动中')
        elif self._music_on:
            self._music_chip.setText('<span style="color:#5ce1e6">●</span> 节拍律动中')
        else:
            self._music_chip.setText('<span style="color:#7c8699">●</span> 未开启')

    def _refresh_audio_devices(self):
        inputs = audio_mod.list_inputs()
        current = self._audio_device_id or audio_mod.preferred_input(inputs)
        self._audio_combo.blockSignals(True)
        self._audio_combo.clear()
        for item in inputs:
            label = item["name"] + (" · 环回" if item["loopback"] else "")
            self._audio_combo.addItem(label, item["id"])
        idx = self._audio_combo.findData(current)
        if idx < 0 and self._audio_combo.count():
            idx = 0
        if idx >= 0:
            self._audio_combo.setCurrentIndex(idx)
            self._audio_device_id = self._audio_combo.itemData(idx)
        self._audio_combo.blockSignals(False)
        if not inputs:
            self._audio_label.setText("未检测到音频输入设备；可使用节拍律动预览")
        else:
            loop = [i for i in inputs if i["loopback"]]
            if loop:
                self._audio_label.setText("检测到环回设备：%s · 选择后开启音频律动" % loop[0]["name"])
            else:
                self._audio_label.setText("未检测到 BlackHole 等环回设备；可选择麦克风或使用节拍律动")

    def _on_audio_device_changed(self, index: int):
        did = self._audio_combo.itemData(index)
        if not did:
            return
        self._audio_device_id = did
        if self._audio_on:
            self._restart_audio()

    def _restart_audio(self):
        if not self._audio_on:
            return
        did = self._audio_device_id
        if did and self._audio.start(did):
            self._audio_label.setText("正在监听：%s" % self._audio.device_name())
        else:
            self._audio_on = False
            self._audio_btn.blockSignals(True)
            self._audio_btn.setChecked(False)
            self._audio_btn.blockSignals(False)
            self._audio_btn.setText("开启音频律动")
            self._update_music_chip()

    def _on_audio_toggled(self, checked: bool):
        if checked:
            if self._music_on:
                self._music_btn.blockSignals(True)
                self._music_btn.setChecked(False)
                self._music_btn.blockSignals(False)
                self._music_on = False
                self._music_btn.setText("节拍律动")
            did = self._audio_device_id or self._audio_combo.currentData()
            if not did:
                self._audio_btn.blockSignals(True)
                self._audio_btn.setChecked(False)
                self._audio_btn.blockSignals(False)
                self._audio_label.setText("未检测到音频输入设备")
                return
            if not self._audio.start(did):
                self._audio_btn.blockSignals(True)
                self._audio_btn.setChecked(False)
                self._audio_btn.blockSignals(False)
                self._audio_on = False
                self._audio_btn.setText("开启音频律动")
                self._update_music_chip()
                return
            self._audio_on = True
            self._audio_btn.setText("关闭音频律动")
            self._audio_label.setText("正在监听：%s" % self._audio.device_name())
        else:
            self._audio.stop()
            self._audio_on = False
            self._audio_btn.setText("开启音频律动")
            if self._link is not None and self._link.is_connected():
                self._link.set_brightness(self._val)
            self._audio_label.setText("音频律动已关闭")
        self._update_music_chip()
        self._apply_preview()

    def _on_audio_level(self, level: float, low: float, high: float):
        self._audio_level = max(0.0, min(1.0, float(level)))
        self._audio_low = max(0.0, min(1.0, float(low)))
        self._audio_high = max(0.0, min(1.0, float(high)))
        if self._audio_on and self._audio_counter % 8 == 0:
            self._audio_label.setText(
                "正在监听：%s · 电平 %d%% · 低频 %d%% · 高频 %d%%" % (
                    self._audio.device_name(), int(self._audio_level * 100),
                    int(self._audio_low * 100), int(self._audio_high * 100),
                )
            )

    def _on_audio_error(self, message: str):
        if self._audio_on:
            self._audio.stop()
            self._audio_on = False
            self._audio_btn.blockSignals(True)
            self._audio_btn.setChecked(False)
            self._audio_btn.blockSignals(False)
            self._audio_btn.setText("开启音频律动")
            if self._link is not None and self._link.is_connected():
                self._link.set_brightness(self._val)
            self._update_music_chip()
        self._audio_label.setText("音频错误：%s" % message)

    def _on_music_toggled(self, checked: bool):
        if checked and self._audio_on:
            self._audio_btn.blockSignals(True)
            self._audio_btn.setChecked(False)
            self._audio_btn.blockSignals(False)
            self._audio.stop()
            self._audio_on = False
            self._audio_btn.setText("开启音频律动")
        self._music_on = checked
        self._music_btn.setText("关闭节拍律动" if checked else "节拍律动")
        self._update_music_chip()
        if not checked and not self._audio_on and self._link is not None and self._link.is_connected():
            self._link.set_brightness(self._val)
        self._apply_preview()

    # ---------- 预览 ----------
    def _speed_mult(self) -> float:
        return 0.4 + (self._speed - 10) / 90.0 * 1.6

    def _tick_preview(self):
        mode = self._mode if self._enabled else 0
        dynamic = mode in light_mod.DYNAMIC_MODES
        if not dynamic and not self._music_on and not self._audio_on:
            return
        if dynamic:
            self._phase += 0.55 * self._speed_mult()
        if self._music_on:
            self._music_phase += 0.22
            self._music_counter += 1
        if self._audio_on:
            self._audio_counter += 1
            self._audio_level *= 0.94
        self._apply_preview()
        if (self._link is not None and self._link.is_connected()
                and self._sync_pending is None):
            if self._audio_on and self._audio_counter % 4 == 0:
                level = 0.25 + 0.75 * self._audio_level
                self._link.set_brightness(max(1, int(self._val * level)))
            elif self._music_on and self._music_counter % 4 == 0:
                level = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(self._music_phase))
                self._link.set_brightness(max(1, int(self._val * level)))

    def _apply_preview(self):
        mode = self._mode if self._enabled else 0
        val = self._val
        if self._audio_on:
            level = 0.25 + 0.75 * self._audio_level
            val = max(1, int(self._val * level))
        elif self._music_on:
            level = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(self._music_phase))
            val = max(1, int(self._val * level))
        frame = light_mod.compute_frame(mode, self._hue, self._sat, val, int(self._phase) & 0xFF, True, len(ALL_KEYS))
        colors = {ALL_KEYS[i].code: frame[i] for i in range(len(ALL_KEYS))}
        self.keyboard.set_key_colors(colors)

    def _update_labels(self):
        mode = self._mode if self._enabled else 0
        name = light_mod.MODE_NAMES.get(mode, "未知")
        self._mode_chip.setText('<b style="color:#eafcff">%s</b>' % name)
        extra = ""
        if self._audio_on:
            extra = " · 音频律动 %d%%" % int(self._audio_level * 100)
        elif self._music_on:
            extra = " · 节拍律动"
        self._preview_label.setText(
            "当前灯效: %s · 亮度 %d%% · 色相 %d°%s" % (
                name, int(round(self._val / 255.0 * 100)), light_mod.hue_byte_to_deg(self._hue), extra,
            )
        )
        on = self._enabled and mode != 0
        self._status_grid.set_cells([
            ("当前灯效", name, ""),
            ("背光开关", "开启" if on else "关闭", ""),
            ("亮度", "%d%%" % int(round(self._val / 255.0 * 100)), ""),
            ("色相 / 饱和", "%d° · %d%%" % (
                light_mod.hue_byte_to_deg(self._hue), int(round(self._sat / 255.0 * 100)),
            ), ""),
        ])

    # ---------- 自定义预设 ----------
    def _load_presets(self):
        try:
            with open(self._presets_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                return [p for p in data if isinstance(p, dict)]
        except (OSError, ValueError):
            pass
        return []

    def _save_presets(self):
        try:
            os.makedirs(os.path.dirname(self._presets_path), exist_ok=True)
            with open(self._presets_path, "w", encoding="utf-8") as f:
                json.dump(self._saved, f, ensure_ascii=False, indent=1)
        except OSError:
            pass

    def _on_save_preset(self):
        name = "预设 %d" % (len(self._saved) + 1)
        self._saved.append({
            "name": name,
            "mode": self._mode,
            "hue": self._hue,
            "sat": self._sat,
            "val": self._val,
            "speed": self._speed,
        })
        self._save_presets()
        self._rebuild_saved()
        self._preview_label.setText("已保存: %s" % name)

    def _apply_saved(self, preset: dict):
        self._cancel_sync_pending()
        self._syncing = True
        try:
            self._mode = int(preset.get("mode", 7))
            self._hue = int(preset.get("hue", 0))
            self._sat = int(preset.get("sat", 255))
            self._val = int(preset.get("val", 128))
            self._speed = int(preset.get("speed", 40))
            btn = self._preset_buttons.get(self._mode)
            if btn is not None:
                btn.setChecked(True)
            self._bright_slider.set_value(int(round(self._val / 255.0 * 100)))
            self._sat_slider.set_value(int(round(self._sat / 255.0 * 100)))
            self._hue_slider.set_value(light_mod.hue_byte_to_deg(self._hue))
            self._speed_slider.set_value(self._speed)
        finally:
            self._syncing = False
        if self._link is not None and self._link.is_connected():
            self._link.set_mode(self._mode)
            self._link.set_brightness(self._val)
            self._link.set_hue(self._hue)
            self._link.set_sat(self._sat)
        self._update_labels()
        self._apply_preview()

    def _clear_saved(self):
        self._saved = []
        self._save_presets()
        self._rebuild_saved()

    def _rebuild_saved(self):
        while self._saved_grid.count():
            item = self._saved_grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        if not self._saved:
            self._saved_header.setText("我的预设 · 暂无")
            return
        self._saved_header.setText("我的预设 · %d 个" % len(self._saved))
        for i, preset in enumerate(self._saved):
            btn = TinyButton(str(preset.get("name", "预设")))
            btn.clicked.connect(lambda checked=False, p=preset: self._apply_saved(p))
            self._saved_grid.addWidget(btn, i // 4, i % 4)
        clear = LinkLabel("清空")
        clear.mousePressEvent = lambda e: self._clear_saved()
        self._saved_grid.addWidget(clear, len(self._saved) // 4, len(self._saved) % 4)

    def reload_data(self):
        self._saved = self._load_presets()
        self._rebuild_saved()
        self._refresh_audio_devices()

    def shutdown(self):
        self._sync_timer.stop()
        self._timer.stop()
        self._audio.stop()
        if (self._music_on or self._audio_on) and self._link is not None and self._link.is_connected():
            self._link.set_brightness(self._val)
