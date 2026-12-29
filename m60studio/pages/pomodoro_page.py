# -*- coding: utf-8 -*-
"""番茄钟页(M5):专注/休息循环、键盘 LED 倒计时进度、结束通知与灯闪。"""
from __future__ import annotations

import datetime
import json
import math
import os
import subprocess
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QHBoxLayout,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import theme
from ..core import games as game_mod
from ..core.settings import SettingsStore
from ..core.stats import StatsStore, data_root
from ..keyboard_layout import ALL_KEYS
from ..widgets.common import (Card, Chip, TinyButton, font, make_label,
                              style_accent_button, style_checkbox)
from ..widgets.keyboard import KeyboardWidget
from ..widgets.light_card import GradientSlider
from .stats_page import StatusGrid

BAR_CODES = [
    "Digit1", "Digit2", "Digit3", "Digit4", "Digit5", "Digit6",
    "Digit7", "Digit8", "Digit9", "Digit0", "Minus", "Equal",
]
COLOR_FOCUS = (92, 225, 230)
COLOR_BREAK = (52, 211, 153)
COLOR_WARN = (255, 107, 69)
COLOR_IDLE = (22, 48, 58)
COLOR_DONE = (70, 46, 34)


class PrimaryButton(QPushButton):
    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFont(font(12, QFont.Weight.DemiBold))
        style_accent_button(self, padding="8px 18px")


class TimerRing(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._remaining = 25 * 60
        self._total = 25 * 60
        self._phase = "idle"
        self._running = False
        self.setFixedSize(260, 260)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def set_state(self, remaining: float, total: float, phase: str, running: bool):
        self._remaining = max(0.0, remaining)
        self._total = max(1.0, total)
        self._phase = phase
        self._running = running
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w, h = self.width(), self.height()
        cx, cy = w / 2.0, h / 2.0
        radius = min(w, h) / 2.0 - 18
        ring = QRectF(cx - radius, cy - radius, radius * 2, radius * 2)

        if self._phase == "focus":
            color = QColor(*COLOR_FOCUS)
        elif self._phase == "break":
            color = QColor(*COLOR_BREAK)
        elif self._phase == "done":
            color = QColor(*COLOR_WARN)
        else:
            color = QColor(120, 132, 150)

        glow = QRadialGradient(QPointF(cx, cy), radius * 1.25)
        glow.setColorAt(0.0, QColor(color.red(), color.green(), color.blue(), 34 if self._running else 16))
        glow.setColorAt(1.0, QColor(color.red(), color.green(), color.blue(), 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(glow))
        p.drawEllipse(QRectF(cx - radius * 1.25, cy - radius * 1.25, radius * 2.5, radius * 2.5))

        track = QPen(theme.soft(22), 12)
        track.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(track)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(ring)

        frac = max(0.0, min(1.0, self._remaining / self._total))
        if self._phase in ("focus", "break") and frac > 0:
            arc_rect = ring.adjusted(0, 0, 0, 0)
            glow_pen = QPen(QColor(color.red(), color.green(), color.blue(), 46), 24)
            glow_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(glow_pen)
            p.drawArc(arc_rect, 90 * 16, int(-360 * 16 * frac))
            pen = QPen(color, 12)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawArc(arc_rect, 90 * 16, int(-360 * 16 * frac))

        secs = int(math.ceil(self._remaining - 1e-6)) if self._remaining > 0 else 0
        mm, ss = divmod(max(0, secs), 60)
        p.setFont(font(54, QFont.Weight.DemiBold, spacing=-1.0, mono=True))
        p.setPen(QColor(theme.TEXT))
        p.drawText(QRectF(0, cy - 44, w, 66), Qt.AlignmentFlag.AlignCenter, "%02d:%02d" % (mm, ss))

        if self._phase == "focus":
            phase_text = "专注中" if self._running else "已暂停"
            phase_color = theme.ACCENT
        elif self._phase == "break":
            phase_text = "休息中" if self._running else "休息暂停"
            phase_color = theme.MINT
        elif self._phase == "done":
            phase_text = "本轮完成"
            phase_color = theme.WARM_TEXT
        else:
            phase_text = "准备开始"
            phase_color = theme.SECONDARY
        p.setFont(font(13, QFont.Weight.DemiBold, spacing=0.4))
        p.setPen(QColor(phase_color))
        p.drawText(QRectF(0, cy + 26, w, 22), Qt.AlignmentFlag.AlignCenter, phase_text)

        p.setFont(font(10.5))
        p.setPen(QColor(theme.MUTED2))
        p.drawText(QRectF(0, cy + 50, w, 18), Qt.AlignmentFlag.AlignCenter, "M60 · 番茄钟")


class PomodoroPage(QWidget):
    pomodoro_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._link = None
        self._store = StatsStore()
        self._settings = SettingsStore()
        self._config_path = os.path.join(data_root(), "pomodoro.json")
        self._focus_min = 25
        self._break_min = 5
        self._cycles_target = 4
        self._phase = "idle"
        self._running = False
        self._remaining = 25 * 60.0
        self._total = 25 * 60.0
        self._session_cycles = 0
        self._last_tick = 0.0
        self._last_led_sec = -1
        self._led_phase = 0.0
        self._last_sent = None
        self._device_overridden = False
        self._hidden = False
        self._flashing = False
        self._flash_step = 0
        self._flash_color = COLOR_FOCUS
        self._message = "设置时长后点击「开始专注」"

        self._load_config()
        self._remaining = self._total = float(self._focus_min * 60)

        self._timer = QTimer(self)
        self._timer.setInterval(200)
        self._timer.timeout.connect(self._on_tick)
        self._flash_timer = QTimer(self)
        self._flash_timer.setInterval(170)
        self._flash_timer.timeout.connect(self._on_flash_tick)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 22, 24, 24)
        root.setSpacing(16)
        root.addWidget(self._build_topbar())

        grid = QHBoxLayout()
        grid.setSpacing(16)
        left = QVBoxLayout()
        left.setSpacing(16)
        left.addWidget(self._build_timer_card())
        left.addWidget(self._build_keyboard_card())
        left.addStretch(1)
        grid.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(16)
        self._settings_card = self._build_settings_card()
        self._settings_card.setFixedWidth(318)
        right.addWidget(self._settings_card)
        self._stats_card = self._build_stats_card()
        self._stats_card.setFixedWidth(318)
        right.addWidget(self._stats_card)
        self._remind_card = self._build_remind_card()
        self._remind_card.setFixedWidth(318)
        right.addWidget(self._remind_card)
        right.addStretch(1)
        grid.addLayout(right)
        root.addLayout(grid, 1)

        self._update_ui()
        self._update_leds(force=True)

    # ---------- 配置 ----------
    def _load_config(self):
        data = {}
        try:
            with open(self._config_path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                data = loaded
        except (OSError, ValueError):
            pass
        self._focus_min = max(5, min(60, int(data.get("focus_min", 25))))
        self._break_min = max(1, min(30, int(data.get("break_min", 5))))
        self._cycles_target = max(1, min(8, int(data.get("cycles", 4))))

    def _save_config(self):
        try:
            os.makedirs(os.path.dirname(self._config_path), exist_ok=True)
            with open(self._config_path, "w", encoding="utf-8") as f:
                json.dump({
                    "focus_min": self._focus_min,
                    "break_min": self._break_min,
                    "cycles": self._cycles_target,
                }, f, ensure_ascii=False, indent=1)
        except OSError:
            pass

    def reload_data(self):
        self._store = StatsStore()
        self._settings = SettingsStore()
        self._load_config()
        if self._phase in ("idle", "done"):
            self._remaining = self._total = float(self._focus_min * 60)
        self._sync_sliders()
        self._sync_checks()
        self._update_ui()
        self._update_leds(force=True)

    # ---------- 构建 ----------
    def _build_topbar(self) -> QWidget:
        bar = QWidget()
        hl = QHBoxLayout(bar)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(12)
        titles = QVBoxLayout()
        titles.setSpacing(5)
        titles.addWidget(make_label("番茄钟", 22, QFont.Weight.DemiBold, spacing=0.2))
        titles.addWidget(make_label(
            "专注 / 休息循环 · 键盘数字行 LED 倒计时 · 结束通知与灯闪",
            12, QFont.Weight.Normal, theme.MUTED,
        ))
        hl.addLayout(titles)
        hl.addStretch(1)
        self._today_chip = Chip('今日 <b style="color:#eafcff">0</b> 个番茄')
        hl.addWidget(self._today_chip)
        self._status_chip = Chip('<span style="color:#7c8699">●</span> 待开始')
        hl.addWidget(self._status_chip)
        return bar

    def _build_timer_card(self) -> Card:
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
        titles.addWidget(make_label("专注计时", 14, QFont.Weight.DemiBold, spacing=0.2))
        titles.addWidget(make_label("专注结束自动进入休息，完成设定循环后结束", 11, QFont.Weight.Normal, theme.MUTED))
        hl.addLayout(titles)
        hl.addStretch(1)
        self._phase_chip = Chip('<b style="color:#eafcff">准备开始</b>')
        hl.addWidget(self._phase_chip)
        root.addWidget(head)

        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(18, 14, 18, 8)
        bl.setSpacing(12)
        self._ring = TimerRing()
        bl.addWidget(self._ring, 0, Qt.AlignmentFlag.AlignHCenter)
        self._message_label = make_label(self._message, 12, QFont.Weight.Normal, theme.SECONDARY)
        self._message_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        bl.addWidget(self._message_label)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        self._start_btn = PrimaryButton("开始专注")
        self._start_btn.clicked.connect(self._on_start_pause)
        row.addWidget(self._start_btn)
        self._reset_btn = TinyButton("重置")
        self._reset_btn.clicked.connect(self._on_reset)
        row.addWidget(self._reset_btn)
        self._skip_btn = TinyButton("跳过")
        self._skip_btn.clicked.connect(self._on_skip)
        row.addWidget(self._skip_btn)
        row.addStretch(1)
        bl.addLayout(row)
        root.addWidget(body)
        return card

    def _build_keyboard_card(self) -> Card:
        card = Card()
        root = QVBoxLayout(card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        head = QWidget()
        hl = QHBoxLayout(head)
        hl.setContentsMargins(18, 14, 18, 0)
        hl.setSpacing(12)
        titles = QVBoxLayout()
        titles.setSpacing(3)
        titles.addWidget(make_label("键盘灯效进度", 14, QFont.Weight.DemiBold, spacing=0.2))
        titles.addWidget(make_label("数字行 1–= 共 12 段显示剩余时间，随倒计时呼吸渐灭", 11, QFont.Weight.Normal, theme.MUTED))
        hl.addLayout(titles)
        hl.addStretch(1)
        self._led_chip = Chip('<b style="color:#eafcff">12 段</b>')
        hl.addWidget(self._led_chip)
        root.addWidget(head)
        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(22, 16, 22, 4)
        self.keyboard = KeyboardWidget()
        wl.addWidget(self.keyboard)
        root.addWidget(wrap)
        foot = QWidget()
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(22, 8, 22, 14)
        fl.setSpacing(12)
        self._led_label = make_label("", 11, QFont.Weight.Normal, theme.MUTED2)
        fl.addWidget(self._led_label)
        fl.addStretch(1)
        fl.addWidget(make_label("专注青色 · 休息绿色 · 最后 10% 暖橙", 11, QFont.Weight.Normal, theme.MUTED2))
        root.addWidget(foot)
        return card

    def _build_settings_card(self) -> Card:
        card = Card()
        root = QVBoxLayout(card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        head = QWidget()
        hl = QVBoxLayout(head)
        hl.setContentsMargins(18, 14, 18, 0)
        hl.setSpacing(3)
        hl.addWidget(make_label("时长设置", 14, QFont.Weight.DemiBold, spacing=0.2))
        hl.addWidget(make_label("修改后立即保存，空闲时同步到计时器", 11, QFont.Weight.Normal, theme.MUTED))
        root.addWidget(head)
        self._focus_slider, self._focus_out = self._add_slider(root, "专注", 5, 60, self._focus_min, "分钟", theme.ACCENT)
        self._break_slider, self._break_out = self._add_slider(root, "休息", 1, 30, self._break_min, "分钟", theme.GREEN)
        self._cycles_slider, self._cycles_out = self._add_slider(root, "循环", 1, 8, self._cycles_target, "个", theme.ACCENT2)
        self._focus_slider.valueChanged.connect(self._on_focus_changed)
        self._break_slider.valueChanged.connect(self._on_break_changed)
        self._cycles_slider.valueChanged.connect(self._on_cycles_changed)
        root.addSpacing(10)
        return card

    def _add_slider(self, root, label, minimum, maximum, value, unit, accent):
        row = QWidget()
        rl = QHBoxLayout(row)
        rl.setContentsMargins(18, 6, 18, 0)
        rl.setSpacing(10)
        lbl = make_label(label, 11.5, QFont.Weight.Normal, theme.SECONDARY)
        lbl.setFixedWidth(36)
        rl.addWidget(lbl)
        slider = GradientSlider(minimum, maximum, value, "fill", accent)
        rl.addWidget(slider, 1)
        out = make_label("", 10.5, QFont.Weight.Normal, theme.SOFT_TEXT, mono=True)
        out.setFixedWidth(52)
        out.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        out.setText("%d %s" % (value, unit))
        slider.valueChanged.connect(lambda v, o=out, u=unit: o.setText("%d %s" % (v, u)))
        rl.addWidget(out)
        root.addWidget(row)
        return slider, out

    def _build_stats_card(self) -> Card:
        card = Card()
        root = QVBoxLayout(card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        head = QWidget()
        hl = QVBoxLayout(head)
        hl.setContentsMargins(18, 14, 18, 0)
        hl.setSpacing(3)
        hl.addWidget(make_label("今日统计", 14, QFont.Weight.DemiBold, spacing=0.2))
        hl.addWidget(make_label("完成番茄数与专注时长自动写入统计", 11, QFont.Weight.Normal, theme.MUTED))
        root.addWidget(head)
        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(16, 10, 16, 14)
        self._stats_grid = StatusGrid([
            ("完成番茄", "0 个", ""),
            ("专注时长", "0 分钟", ""),
            ("本轮进度", "0/4", ""),
            ("当前阶段", "待开始", ""),
        ])
        wl.addWidget(self._stats_grid)
        root.addWidget(wrap)
        return card

    def _build_remind_card(self) -> Card:
        card = Card()
        root = QVBoxLayout(card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        head = QWidget()
        hl = QVBoxLayout(head)
        hl.setContentsMargins(18, 14, 18, 0)
        hl.setSpacing(3)
        hl.addWidget(make_label("结束提醒", 14, QFont.Weight.DemiBold, spacing=0.2))
        hl.addWidget(make_label("专注/休息结束时触发", 11, QFont.Weight.Normal, theme.MUTED))
        root.addWidget(head)
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(18, 8, 18, 14)
        bl.setSpacing(6)
        self._notify_check = self._add_check(bl, "系统通知", "notify")
        self._sound_check = self._add_check(bl, "提示音", "sound")
        self._led_check = self._add_check(bl, "键盘灯闪", "led_alert")
        root.addWidget(body)
        return card

    def _add_check(self, layout, text, key):
        cb = QCheckBox(text)
        cb.setFont(font(11.5))
        style_checkbox(cb)
        cb.setChecked(bool(self._settings.get(key, True)))
        cb.toggled.connect(lambda checked, k=key: self._settings.set(k, bool(checked)))
        layout.addWidget(cb)
        return cb

    def _sync_sliders(self):
        for slider, value in (
            (self._focus_slider, self._focus_min),
            (self._break_slider, self._break_min),
            (self._cycles_slider, self._cycles_target),
        ):
            slider.blockSignals(True)
            slider.set_value(value)
            slider.blockSignals(False)
        self._focus_out.setText("%d 分钟" % self._focus_min)
        self._break_out.setText("%d 分钟" % self._break_min)
        self._cycles_out.setText("%d 个" % self._cycles_target)

    def _sync_checks(self):
        for cb, key in (
            (self._notify_check, "notify"),
            (self._sound_check, "sound"),
            (self._led_check, "led_alert"),
        ):
            cb.blockSignals(True)
            cb.setChecked(bool(self._settings.get(key, True)))
            cb.blockSignals(False)

    # ---------- 设置回调 ----------
    def _on_focus_changed(self, value: int):
        self._focus_min = int(value)
        self._save_config()
        if self._phase in ("idle", "done"):
            self._phase = "idle"
            self._remaining = self._total = float(self._focus_min * 60)
            self._update_ui()
            self._update_leds(force=True)

    def _on_break_changed(self, value: int):
        self._break_min = int(value)
        self._save_config()
        if self._phase == "break" and not self._running:
            self._remaining = self._total = float(self._break_min * 60)
            self._update_ui()

    def _on_cycles_changed(self, value: int):
        self._cycles_target = int(value)
        self._save_config()
        self._update_ui()

    # ---------- 计时控制 ----------
    def _on_start_pause(self):
        if self._running:
            self._running = False
            self._timer.stop()
            self._message = "已暂停，点击「继续」恢复"
            self._update_ui()
            self._update_leds(force=True)
            return
        if self._phase in ("idle", "done"):
            self._session_cycles = 0
            self._begin_phase("focus")
        else:
            self._running = True
            self._last_tick = time.monotonic()
            self._timer.start()
            self._message = "专注中…" if self._phase == "focus" else "休息中…"
            self._update_ui()
            self._update_leds(force=True)

    def _on_reset(self):
        self._timer.stop()
        self._flash_timer.stop()
        self._flashing = False
        self._running = False
        self._phase = "idle"
        self._session_cycles = 0
        self._remaining = self._total = float(self._focus_min * 60)
        self._message = "已重置，点击「开始专注」重新开始"
        self._restore_device_leds()
        self._update_ui()
        self._update_leds(force=True)

    def _on_skip(self):
        if self._phase == "idle":
            self._on_start_pause()
            return
        if self._phase == "focus":
            self._begin_phase("break")
        elif self._phase == "break":
            if self._session_cycles >= self._cycles_target:
                self._finish_all()
            else:
                self._begin_phase("focus")
        else:
            self._on_start_pause()

    def _begin_phase(self, phase: str):
        self._phase = phase
        self._total = float((self._focus_min if phase == "focus" else self._break_min) * 60)
        self._remaining = self._total
        self._running = True
        self._last_tick = time.monotonic()
        self._last_led_sec = -1
        self._timer.start()
        self._message = "专注中…" if phase == "focus" else "休息中…放松一下"
        self._update_ui()
        self._update_leds(force=True)

    def _finish_all(self):
        self._timer.stop()
        self._running = False
        self._phase = "done"
        self._remaining = 0.0
        self._message = "本轮 %d 个番茄全部完成！" % self._cycles_target
        self._update_ui()
        self._update_leds(force=True)

    def _on_tick(self):
        if not self._running:
            return
        now = time.monotonic()
        dt = max(0.0, min(2.0, now - self._last_tick))
        self._last_tick = now
        self._remaining -= dt
        self._led_phase += 0.16
        if self._remaining <= 0:
            self._remaining = 0.0
            self._complete_phase()
            return
        self._ring.set_state(self._remaining, self._total, self._phase, self._running)
        sec = int(self._remaining)
        if sec != self._last_led_sec:
            self._last_led_sec = sec
            self._update_leds()
            self._update_stats_grid()

    def _complete_phase(self):
        self._timer.stop()
        self._running = False
        finished = self._phase
        if finished == "focus":
            self._session_cycles += 1
            self._store.record_pomodoro(self._focus_min * 60)
            self._store.flush()
            self.pomodoro_changed.emit()
            if self._session_cycles >= self._cycles_target:
                self._finish_all()
                self._alert("番茄钟完成", "本轮 %d 个番茄全部完成！" % self._cycles_target, COLOR_WARN)
                return
            self._begin_phase("break")
            self._alert("专注完成", "休息 %d 分钟，放松一下" % self._break_min, COLOR_BREAK)
        elif finished == "break":
            if self._session_cycles >= self._cycles_target:
                self._finish_all()
                self._alert("番茄钟完成", "本轮 %d 个番茄全部完成！" % self._cycles_target, COLOR_WARN)
            else:
                self._begin_phase("focus")
                self._alert("休息结束", "开始第 %d 个番茄" % (self._session_cycles + 1), COLOR_FOCUS)
        else:
            self._finish_all()

    # ---------- 提醒 ----------
    def _alert(self, title: str, body: str, color):
        if self._settings.get("notify", True):
            self._notify(title, body)
        if self._settings.get("sound", True):
            app = QApplication.instance()
            if app is not None:
                app.beep()
                QTimer.singleShot(180, app.beep)
        if self._settings.get("led_alert", True) and not self._hidden:
            self._start_flash(color)

    def _notify(self, title: str, body: str):
        def esc(s):
            return s.replace("\\", "\\\\").replace('"', '\\"')
        script = 'display notification "%s" with title "M60 Studio" subtitle "%s"' % (esc(body), esc(title))
        try:
            subprocess.Popen(
                ["osascript", "-e", script],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError:
            pass

    def _start_flash(self, color):
        self._flash_color = color
        self._flash_step = 0
        self._flashing = True
        self._flash_timer.start()
        self._on_flash_tick()

    def _on_flash_tick(self):
        if not self._flashing:
            return
        self._flash_step += 1
        if self._flash_step > 8:
            self._flash_timer.stop()
            self._flashing = False
            self._update_leds(force=True)
            return
        if self._flash_step % 2 == 1:
            colors = {code: self._flash_color for code in BAR_CODES}
        else:
            colors = {code: (0, 0, 0) for code in BAR_CODES}
        self._send_frame(colors)

    # ---------- LED ----------
    def _bar_colors(self):
        if self._phase == "idle":
            return {code: COLOR_IDLE for code in BAR_CODES}
        if self._phase == "done":
            return {code: COLOR_DONE for code in BAR_CODES}
        frac = max(0.0, min(1.0, self._remaining / max(1.0, self._total)))
        lit = int(math.ceil(frac * len(BAR_CODES))) if frac > 0 else 0
        if self._phase == "focus":
            base = COLOR_WARN if frac <= 0.1 else COLOR_FOCUS
        else:
            base = COLOR_BREAK
        breathe = 0.62 + 0.38 * (0.5 + 0.5 * math.sin(self._led_phase))
        if not self._running:
            breathe = 0.45
        scale = max(0.0, min(1.0, breathe))
        color = tuple(int(c * scale) for c in base)
        colors = {}
        for i, code in enumerate(BAR_CODES):
            colors[code] = color if i < lit else (0, 0, 0)
        return colors

    def _update_leds(self, force: bool = False):
        if self._flashing:
            return
        colors = self._bar_colors()
        all_colors = {k.code: (0, 0, 0) for k in ALL_KEYS}
        all_colors.update(colors)
        self.keyboard.set_key_colors(all_colors)
        if self._phase in ("idle", "done"):
            self._restore_device_leds()
            self._led_label.setText("空闲状态 · 键盘恢复原灯效" if self._phase == "idle" else "本轮完成 · 键盘恢复原灯效")
            self._led_chip.setText('<b style="color:#eafcff">%d 段</b>' % len(BAR_CODES))
            return
        lit = sum(1 for c in colors.values() if c[0] or c[1] or c[2])
        self._led_label.setText("剩余 %d / %d 段 · %s" % (
            lit, len(BAR_CODES), "专注" if self._phase == "focus" else "休息",
        ))
        self._led_chip.setText('<b style="color:#eafcff">%d 段</b>' % lit)
        self._send_frame(colors, force=force)

    def _send_frame(self, colors: dict, force: bool = False):
        all_colors = {k.code: (0, 0, 0) for k in ALL_KEYS}
        all_colors.update(colors)
        self.keyboard.set_key_colors(all_colors)
        if self._hidden:
            return
        if self._link is None or not self._link.is_connected():
            return
        leds = []
        for code, rgb in colors.items():
            if rgb[0] or rgb[1] or rgb[2]:
                idx = game_mod.key_index(code)
                if idx >= 0:
                    leds.append((idx, rgb[0], rgb[1], rgb[2]))
        key = tuple(leds)
        if not force and key == self._last_sent:
            return
        self._last_sent = key
        if not leds:
            self._link.send("L leds 0")
            return
        parts = ["L leds", str(len(leds))]
        for idx, r, g, b in leds:
            parts += [str(idx), str(r), str(g), str(b)]
        self._link.send(" ".join(parts))
        self._device_overridden = True

    def _restore_device_leds(self):
        self._last_sent = None
        if self._device_overridden and self._link is not None and self._link.is_connected():
            self._link.send("L restore")
        self._device_overridden = False

    # ---------- UI 更新 ----------
    def _today_day(self):
        return self._store.load_day(datetime.date.today().isoformat())

    def _update_stats_grid(self):
        day = self._today_day()
        count = int(day.get("pomodoro", 0))
        seconds = int(day.get("pomodoro_seconds", 0))
        minutes = int(round(seconds / 60.0))
        if self._phase == "focus":
            phase_text = "专注中" if self._running else "已暂停"
        elif self._phase == "break":
            phase_text = "休息中" if self._running else "休息暂停"
        elif self._phase == "done":
            phase_text = "已完成"
        else:
            phase_text = "待开始"
        self._stats_grid.set_cells([
            ("完成番茄", "%d 个" % count, ""),
            ("专注时长", "%d 分钟" % minutes, ""),
            ("本轮进度", "%d/%d" % (self._session_cycles, self._cycles_target), ""),
            ("当前阶段", phase_text, ""),
        ])
        self._today_chip.setText('今日 <b style="color:#eafcff">%d</b> 个番茄' % count)

    def _update_ui(self):
        self._ring.set_state(self._remaining, self._total, self._phase, self._running)
        self._message_label.setText(self._message)
        if self._phase == "focus":
            phase_text = "专注中" if self._running else "已暂停"
            self._phase_chip.setText('<b style="color:#7eeaf0">%s</b>' % phase_text)
            self._status_chip.setText('<span style="color:#5ce1e6">●</span> %s' % phase_text)
            self._start_btn.setText("暂停" if self._running else "继续")
        elif self._phase == "break":
            phase_text = "休息中" if self._running else "休息暂停"
            self._phase_chip.setText('<b style="color:#7ee8c0">%s</b>' % phase_text)
            self._status_chip.setText('<span style="color:#34d399">●</span> %s' % phase_text)
            self._start_btn.setText("暂停" if self._running else "继续")
        elif self._phase == "done":
            self._phase_chip.setText('<b style="color:#ffb39d">本轮完成</b>')
            self._status_chip.setText('<span style="color:#ffb39d">●</span> 已完成')
            self._start_btn.setText("再来一轮")
        else:
            self._phase_chip.setText('<b style="color:#eafcff">准备开始</b>')
            self._status_chip.setText('<span style="color:#7c8699">●</span> 待开始')
            self._start_btn.setText("开始专注")
        self._update_stats_grid()

    # ---------- 生命周期 ----------
    def set_link(self, link):
        self._link = link
        link.connected_changed.connect(self._on_connected)

    def _on_connected(self, connected: bool):
        if connected and self._phase in ("focus", "break"):
            self._device_overridden = False
            self._last_sent = None
            self._update_leds(force=True)

    def on_leave(self):
        self._hidden = True
        self._restore_device_leds()

    def on_enter(self):
        self._hidden = False
        self._settings = SettingsStore()
        self._sync_checks()
        self._update_ui()
        self._update_leds(force=True)

    def showEvent(self, event):
        self._hidden = False
        self._settings = SettingsStore()
        self._sync_checks()
        self._update_ui()
        self._update_leds(force=True)
        super().showEvent(event)

    def hideEvent(self, event):
        self._hidden = True
        self._restore_device_leds()
        super().hideEvent(event)

    def shutdown(self):
        self._timer.stop()
        self._flash_timer.stop()
        self._flashing = False
        self._restore_device_leds()
        self._save_config()
        self._store.flush()
