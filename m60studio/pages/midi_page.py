# -*- coding: utf-8 -*-
"""MIDI 和弦页(M3):和弦键盘 + 步进序列器 + USB-MIDI 输出 + LED 同步指示。"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import theme
from ..core import light as light_mod
from ..core import midi as midi_mod
from ..core.stats import MATRIX_TO_CODE
from ..core.synth import SynthEngine
from ..keyboard_layout import ALL_KEYS
from ..widgets.common import (Card, Chip, LinkLabel, SegmentedControl, TinyButton, font,
                              make_label, rounded_path, style_combo)
from ..widgets.keyboard import KeyboardWidget
from ..widgets.light_card import ColorSwatch, GradientSlider
from ..widgets.piano import PianoWidget
from .light_page import TogglePill

LED_COLORS = [
    (theme.ACCENT, (92, 225, 230)),
    (theme.ACCENT2, (167, 139, 250)),
    (theme.WARM, (255, 107, 69)),
]


def _style_combo(combo: QComboBox):
    combo.setFont(font(11.5))
    style_combo(combo)


class ChordPad(QAbstractButton):
    def __init__(self, chord: dict, parent=None):
        super().__init__(parent)
        self.chord = chord
        self.setFixedHeight(40)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_chord(self, chord: dict):
        self.chord = chord
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w, h = self.width(), self.height()
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        down = self.isDown()
        hover = self.underMouse()
        path = rounded_path(r, 9)
        g = QLinearGradient(0, 0, 0, h)
        if down:
            g.setColorAt(0.0, theme.accent_alpha(60))
            g.setColorAt(1.0, theme.accent_alpha(24))
            p.setPen(QPen(theme.accent_alpha(170), 1))
        else:
            g.setColorAt(0.0, theme.soft(16 if hover else 11))
            g.setColorAt(1.0, theme.soft(6 if hover else 4))
            p.setPen(QPen(theme.soft(46 if hover else 19), 1))
        p.fillPath(path, QBrush(g))
        p.drawPath(path)
        chord = self.chord
        p.setFont(font(13, QFont.Weight.DemiBold, spacing=0.2))
        p.setPen(QColor(theme.STRONG) if down else QColor(theme.TEXT))
        p.drawText(QPointF(10, 19), chord["name"])
        p.setFont(font(9, QFont.Weight.Medium))
        p.setPen(QColor(theme.ACCENT) if down else QColor(theme.MUTED))
        fm = QFontMetricsF(p.font())
        p.drawText(QPointF(w - 10 - fm.horizontalAdvance(chord["degree"]), 18), chord["degree"])
        p.setFont(font(8.5))
        p.setPen(QColor(theme.MUTED))
        p.drawText(QPointF(10, 33), " ".join(chord["note_names"]))


class StepSlot(QAbstractButton):
    def __init__(self, index: int, parent=None):
        super().__init__(parent)
        self.index = index
        self.chord = None
        self.selected = False
        self.playing = False
        self.setFixedHeight(46)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_state(self, chord, selected: bool, playing: bool):
        self.chord = chord
        self.selected = selected
        self.playing = playing
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w, h = self.width(), self.height()
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = rounded_path(r, 10)
        g = QLinearGradient(0, 0, 0, h)
        if self.playing:
            g.setColorAt(0.0, theme.accent_alpha(70))
            g.setColorAt(1.0, theme.accent_alpha(26))
            p.setPen(QPen(theme.accent_alpha(200), 1))
        elif self.selected:
            g.setColorAt(0.0, theme.accent_alpha(26))
            g.setColorAt(1.0, theme.accent_alpha(10))
            p.setPen(QPen(theme.accent_alpha(120), 1))
        else:
            g.setColorAt(0.0, theme.soft(10))
            g.setColorAt(1.0, theme.soft(4))
            p.setPen(QPen(theme.soft(19), 1))
        p.fillPath(path, QBrush(g))
        p.drawPath(path)
        p.setFont(font(9.5, mono=True))
        p.setPen(QColor(theme.MUTED2))
        p.drawText(QPointF(8, 14), str(self.index + 1))
        if self.chord is not None:
            p.setFont(font(12.5, QFont.Weight.DemiBold))
            p.setPen(QColor(theme.STRONG) if (self.playing or self.selected) else QColor(theme.SOFT_TEXT))
            p.drawText(QRectF(0, 14, w, h - 16), Qt.AlignmentFlag.AlignCenter, self.chord["name"])
        else:
            p.setFont(font(12))
            p.setPen(QColor(theme.FAINT))
            p.drawText(QRectF(0, 14, w, h - 16), Qt.AlignmentFlag.AlignCenter, "—")


class MidiPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._link = None
        self._midi = midi_mod.MidiOutput()
        self._synth = SynthEngine(self)
        self._synth_on = True
        self._instrument = "chords"
        self._piano_codes = {}
        self._root_pc = 0
        self._scale = "major"
        self._octave = 4
        self._inversion = 0
        self._play_mode = "chord"
        self._strum_ms = 35
        self._arp_ms = 140
        self._arp_dir = "up"
        self._hold_ms = 650
        self._channel = 0
        self._velocity = 100
        self._led_sync = True
        self._led_color = (92, 225, 230)
        self._current_chord = None
        self._active_notes = set()
        self._gen = 0
        self._diatonic = []
        self._steps = [None] * 8
        self._selected_step = 0
        self._playing_step = -1
        self._seq_running = False
        self._seq_index = 0
        self._bpm = 100
        self._beats = 1
        self._held_codes = set()
        self._key_to_pad = {}
        for i in range(12):
            self._key_to_pad[ALL_KEYS[1 + i].code] = i
            self._key_to_pad[ALL_KEYS[15 + i].code] = i

        self._seq_timer = QTimer(self)
        self._seq_timer.timeout.connect(self._seq_tick)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 12, 22, 10)
        root.setSpacing(10)
        root.addWidget(self._build_topbar())

        grid = QHBoxLayout()
        grid.setSpacing(12)
        left = QVBoxLayout()
        left.setSpacing(10)
        left.addWidget(self._build_chord_card())
        left.addWidget(self._build_sequencer_card())
        left.addStretch(1)
        grid.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(10)
        self._midi_card = self._build_midi_card()
        self._midi_card.setFixedWidth(318)
        right.addWidget(self._midi_card)
        self._synth_card = self._build_synth_card()
        self._synth_card.setFixedWidth(318)
        right.addWidget(self._synth_card)
        self._led_card = self._build_led_card()
        self._led_card.setFixedWidth(318)
        right.addWidget(self._led_card)
        self._current_card = self._build_current_card()
        self._current_card.setFixedWidth(318)
        right.addWidget(self._current_card)
        right.addStretch(1)
        grid.addLayout(right)
        root.addLayout(grid, 1)

        self._refresh_ports()
        self._rebuild_chords()
        self._update_preview(None)
        self._update_slots()
        self._connect_virtual()

    # ---------- 构建 ----------
    def _build_topbar(self) -> QWidget:
        bar = QWidget()
        hl = QHBoxLayout(bar)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(12)
        titles = QVBoxLayout()
        titles.setSpacing(5)
        titles.addWidget(make_label("MIDI 和弦", 22, QFont.Weight.DemiBold, spacing=0.2))
        titles.addWidget(make_label(
            "和弦键盘 + 步进序列器 · USB-MIDI 输出 · LED 同步指示",
            12, QFont.Weight.Normal, theme.MUTED,
        ))
        hl.addLayout(titles)
        hl.addStretch(1)
        self._midi_chip = Chip('<span style="color:#7c8699">●</span> MIDI 未连接')
        hl.addWidget(self._midi_chip)
        return bar

    def _build_chord_card(self) -> Card:
        card = Card()
        root = QVBoxLayout(card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        head = QWidget()
        hl = QHBoxLayout(head)
        hl.setContentsMargins(18, 10, 18, 0)
        hl.setSpacing(10)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addWidget(make_label("和弦键盘", 14, QFont.Weight.DemiBold, spacing=0.2))
        titles.addWidget(make_label(
            "和弦垫试听 / 钢琴模式弹奏 · 点击步进槽可写入序列",
            11, QFont.Weight.Normal, theme.MUTED,
        ))
        hl.addLayout(titles)
        hl.addStretch(1)
        self._instrument_seg = SegmentedControl([("chords", "和弦垫"), ("piano", "钢琴")], "chords", compact=True)
        self._instrument_seg.changed.connect(self._on_instrument_changed)
        hl.addWidget(self._instrument_seg)
        self._key_chip = Chip('<b style="color:#eafcff">C 大调</b>')
        hl.addWidget(self._key_chip)
        root.addWidget(head)

        # 调性 / 音阶 / 八度 / 转位
        row1 = QWidget()
        r1 = QHBoxLayout(row1)
        r1.setContentsMargins(18, 6, 18, 0)
        r1.setSpacing(6)
        r1.addWidget(make_label("调性", 11, QFont.Weight.Normal, theme.MUTED))
        self._root_combo = QComboBox()
        _style_combo(self._root_combo)
        for name in midi_mod.NOTE_NAMES:
            self._root_combo.addItem(name)
        self._root_combo.setFixedWidth(56)
        self._root_combo.currentIndexChanged.connect(self._on_root_changed)
        r1.addWidget(self._root_combo)
        r1.addWidget(make_label("音阶", 11, QFont.Weight.Normal, theme.MUTED))
        self._scale_seg = SegmentedControl([("major", "大调"), ("minor", "小调")], "major", compact=True)
        self._scale_seg.changed.connect(self._on_scale_changed)
        r1.addWidget(self._scale_seg)
        r1.addWidget(make_label("八度", 11, QFont.Weight.Normal, theme.MUTED))
        self._octave_seg = SegmentedControl([("3", "3"), ("4", "4"), ("5", "5")], "4", compact=True)
        self._octave_seg.changed.connect(self._on_octave_changed)
        r1.addWidget(self._octave_seg)
        r1.addWidget(make_label("转位", 11, QFont.Weight.Normal, theme.MUTED))
        self._inv_seg = SegmentedControl([("0", "原位"), ("1", "一转"), ("2", "二转")], "0", compact=True)
        self._inv_seg.changed.connect(self._on_inversion_changed)
        r1.addWidget(self._inv_seg)
        r1.addStretch(1)
        root.addWidget(row1)

        # 演奏方式 / 间隔 / 时值
        row2 = QWidget()
        r2 = QHBoxLayout(row2)
        r2.setContentsMargins(18, 4, 18, 0)
        r2.setSpacing(6)
        r2.addWidget(make_label("演奏", 11, QFont.Weight.Normal, theme.MUTED))
        self._mode_seg = SegmentedControl([("chord", "和弦"), ("strum", "扫弦"), ("arp", "琶音")], "chord", compact=True)
        self._mode_seg.changed.connect(self._on_play_mode_changed)
        r2.addWidget(self._mode_seg)
        r2.addWidget(make_label("间隔", 11, QFont.Weight.Normal, theme.MUTED))
        self._interval_slider = GradientSlider(10, 200, 35, "fill", theme.ACCENT)
        self._interval_slider.setFixedWidth(110)
        self._interval_slider.valueChanged.connect(self._on_interval_changed)
        r2.addWidget(self._interval_slider)
        self._interval_out = make_label("35ms", 10.5, QFont.Weight.Normal, theme.SOFT_TEXT, mono=True)
        self._interval_out.setFixedWidth(44)
        r2.addWidget(self._interval_out)
        r2.addWidget(make_label("时值", 11, QFont.Weight.Normal, theme.MUTED))
        self._hold_slider = GradientSlider(100, 2000, 650, "fill", theme.ACCENT2)
        self._hold_slider.setFixedWidth(110)
        self._hold_slider.valueChanged.connect(self._on_hold_changed)
        r2.addWidget(self._hold_slider)
        self._hold_out = make_label("650ms", 10.5, QFont.Weight.Normal, theme.SOFT_TEXT, mono=True)
        self._hold_out.setFixedWidth(48)
        r2.addWidget(self._hold_out)
        r2.addStretch(1)
        root.addWidget(row2)

        # 12 个和弦垫(紧凑版)
        self._pads_wrap = QWidget()
        gl = QGridLayout(self._pads_wrap)
        gl.setContentsMargins(18, 6, 18, 2)
        gl.setHorizontalSpacing(6)
        gl.setVerticalSpacing(5)
        self._pads = []
        for i in range(12):
            pad = ChordPad({"name": "—", "degree": "", "note_names": [], "notes": []})
            pad.pressed.connect(lambda p=pad: self._on_pad_pressed(p.chord))
            pad.released.connect(self._on_pad_released)
            self._pads.append(pad)
            gl.addWidget(pad, i // 4, i % 4)
        root.addWidget(self._pads_wrap)

        # 钢琴模式:可点击 / 电脑键盘弹奏的迷你钢琴
        self._piano_wrap = QWidget()
        pl = QVBoxLayout(self._piano_wrap)
        pl.setContentsMargins(18, 4, 18, 2)
        self._piano = PianoWidget()
        self._piano.note_on.connect(self._piano_note_on)
        self._piano.note_off.connect(self._piano_note_off)
        pl.addWidget(self._piano)
        self._piano_wrap.setVisible(False)
        root.addWidget(self._piano_wrap)

        # MIDI 层键盘预览
        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(18, 4, 18, 0)
        self.keyboard = KeyboardWidget()
        wl.addWidget(self.keyboard)
        root.addWidget(wrap)

        foot = QWidget()
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(18, 6, 18, 8)
        fl.setSpacing(12)
        self._chord_hint = make_label("按数字行 1–= 或 Q–] 触发 12 个和弦垫；数字行同时对应 C–B 音高类 LED", 11, QFont.Weight.Normal, theme.MUTED2)
        fl.addWidget(self._chord_hint)
        fl.addStretch(1)
        root.addWidget(foot)
        return card

    def _build_sequencer_card(self) -> Card:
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
        titles.addWidget(make_label("步进序列器", 14, QFont.Weight.DemiBold, spacing=0.2))
        titles.addWidget(make_label(
            "8 步循环 · 每步一个和弦 · 按 BPM 播放",
            11, QFont.Weight.Normal, theme.MUTED,
        ))
        hl.addLayout(titles)
        hl.addStretch(1)
        self._seq_chip = Chip('<span style="color:#7c8699">●</span> 停止')
        hl.addWidget(self._seq_chip)
        root.addWidget(head)

        ctrl = QWidget()
        cl = QHBoxLayout(ctrl)
        cl.setContentsMargins(18, 6, 18, 0)
        cl.setSpacing(8)
        self._seq_btn = TinyButton("▶ 播放")
        self._seq_btn.clicked.connect(self._on_seq_toggle)
        cl.addWidget(self._seq_btn)
        cl.addWidget(make_label("BPM", 11, QFont.Weight.Normal, theme.MUTED))
        self._bpm_slider = GradientSlider(60, 180, 100, "fill", theme.ACCENT)
        self._bpm_slider.setFixedWidth(110)
        self._bpm_slider.valueChanged.connect(self._on_bpm_changed)
        cl.addWidget(self._bpm_slider)
        self._bpm_out = make_label("100", 10.5, QFont.Weight.Normal, theme.SOFT_TEXT, mono=True)
        self._bpm_out.setFixedWidth(30)
        cl.addWidget(self._bpm_out)
        cl.addWidget(make_label("每步", 11, QFont.Weight.Normal, theme.MUTED))
        self._beats_seg = SegmentedControl([("1", "1 拍"), ("2", "2 拍"), ("4", "4 拍")], "1", compact=True)
        self._beats_seg.changed.connect(self._on_beats_changed)
        cl.addWidget(self._beats_seg)
        cl.addStretch(1)
        root.addWidget(ctrl)

        ctrl2 = QWidget()
        c2 = QHBoxLayout(ctrl2)
        c2.setContentsMargins(18, 6, 18, 0)
        c2.setSpacing(8)
        c2.addWidget(make_label("和弦模板", 11, QFont.Weight.Normal, theme.MUTED))
        self._prog_combo = QComboBox()
        _style_combo(self._prog_combo)
        for name, _ in midi_mod.PROGRESSIONS:
            self._prog_combo.addItem(name)
        self._prog_combo.setFixedWidth(190)
        c2.addWidget(self._prog_combo)
        fill_btn = TinyButton("填充模板")
        fill_btn.clicked.connect(self._on_progression_apply)
        c2.addWidget(fill_btn)
        c2.addStretch(1)
        root.addWidget(ctrl2)

        slots_wrap = QWidget()
        sl = QHBoxLayout(slots_wrap)
        sl.setContentsMargins(18, 6, 18, 0)
        sl.setSpacing(5)
        self._slots = []
        for i in range(8):
            slot = StepSlot(i)
            slot.clicked.connect(lambda checked=False, idx=i: self._on_step_clicked(idx))
            self._slots.append(slot)
            sl.addWidget(slot)
        root.addWidget(slots_wrap)

        foot = QWidget()
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(18, 6, 18, 10)
        fl.setSpacing(10)
        assign_btn = TinyButton("写入选中步")
        assign_btn.clicked.connect(self._on_assign_step)
        fl.addWidget(assign_btn)
        clear = LinkLabel("清空序列")
        clear.mousePressEvent = lambda e: self._on_clear_steps()
        fl.addWidget(clear)
        fl.addStretch(1)
        self._seq_hint = make_label("点击步进槽选中，再按和弦垫试听后写入", 11, QFont.Weight.Normal, theme.MUTED2)
        fl.addWidget(self._seq_hint)
        root.addWidget(foot)
        return card

    def _build_midi_card(self) -> Card:
        card = Card()
        root = QVBoxLayout(card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        head = QWidget()
        hl = QVBoxLayout(head)
        hl.setContentsMargins(18, 14, 18, 0)
        hl.setSpacing(3)
        hl.addWidget(make_label("MIDI 输出", 14, QFont.Weight.DemiBold, spacing=0.2))
        hl.addWidget(make_label("USB-MIDI / 虚拟端口 · 供音乐软件连接", 11, QFont.Weight.Normal, theme.MUTED))
        root.addWidget(head)

        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(18, 10, 18, 14)
        bl.setSpacing(8)
        row = QHBoxLayout()
        row.setSpacing(6)
        self._port_combo = QComboBox()
        _style_combo(self._port_combo)
        row.addWidget(self._port_combo, 1)
        refresh = TinyButton("刷新")
        refresh.clicked.connect(self._refresh_ports)
        row.addWidget(refresh)
        bl.addLayout(row)
        row2 = QHBoxLayout()
        row2.setSpacing(6)
        self._connect_btn = TinyButton("连接")
        self._connect_btn.clicked.connect(self._on_connect_clicked)
        row2.addWidget(self._connect_btn)
        self._midi_status = make_label("未连接", 11, QFont.Weight.Normal, theme.MUTED)
        row2.addWidget(self._midi_status, 1)
        bl.addLayout(row2)

        ch_row = QHBoxLayout()
        ch_row.setSpacing(8)
        ch_row.addWidget(make_label("通道", 11, QFont.Weight.Normal, theme.MUTED))
        self._ch_combo = QComboBox()
        _style_combo(self._ch_combo)
        for i in range(1, 17):
            self._ch_combo.addItem(str(i))
        self._ch_combo.setFixedWidth(56)
        self._ch_combo.currentIndexChanged.connect(lambda i: setattr(self, "_channel", i))
        ch_row.addWidget(self._ch_combo)
        ch_row.addWidget(make_label("力度", 11, QFont.Weight.Normal, theme.MUTED))
        self._vel_slider = GradientSlider(1, 127, 100, "fill", theme.ACCENT)
        self._vel_slider.valueChanged.connect(self._on_velocity_changed)
        ch_row.addWidget(self._vel_slider, 1)
        self._vel_out = make_label("100", 10.5, QFont.Weight.Normal, theme.SOFT_TEXT, mono=True)
        self._vel_out.setFixedWidth(28)
        ch_row.addWidget(self._vel_out)
        bl.addLayout(ch_row)

        stop_btn = TinyButton("全部停止 (All Notes Off)")
        stop_btn.clicked.connect(self._on_all_notes_off)
        bl.addWidget(stop_btn)
        root.addWidget(body)
        return card

    def _build_synth_card(self) -> Card:
        card = Card()
        root = QVBoxLayout(card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        head = QWidget()
        hl = QVBoxLayout(head)
        hl.setContentsMargins(18, 14, 18, 0)
        hl.setSpacing(3)
        hl.addWidget(make_label("内置音源", 14, QFont.Weight.DemiBold, spacing=0.2))
        hl.addWidget(make_label("无需外部音源 · 按下和弦垫即可发声", 11, QFont.Weight.Normal, theme.MUTED))
        root.addWidget(head)
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(18, 10, 18, 14)
        bl.setSpacing(8)
        row = QHBoxLayout()
        row.setSpacing(10)
        self._synth_btn = TogglePill("启用内置音源")
        self._synth_btn.setChecked(True)
        self._synth_btn.toggled.connect(self._on_synth_toggled)
        row.addWidget(self._synth_btn)
        row.addStretch(1)
        bl.addLayout(row)
        vol_row = QHBoxLayout()
        vol_row.setSpacing(8)
        vol_row.addWidget(make_label("音量", 11, QFont.Weight.Normal, theme.MUTED))
        self._vol_slider = GradientSlider(0, 100, 80, "fill", theme.ACCENT)
        self._vol_slider.valueChanged.connect(self._on_synth_volume)
        vol_row.addWidget(self._vol_slider, 1)
        self._vol_out = make_label("80%", 10.5, QFont.Weight.Normal, theme.SOFT_TEXT, mono=True)
        self._vol_out.setFixedWidth(34)
        vol_row.addWidget(self._vol_out)
        bl.addLayout(vol_row)
        if self._synth.is_available():
            self._synth_status = make_label("输出: %s" % self._synth.device_name(), 11, QFont.Weight.Normal, theme.MINT)
        else:
            self._synth_status = make_label("音频输出不可用（缺少 numpy 或音频设备）", 11, QFont.Weight.Normal, theme.WARM_TEXT)
        bl.addWidget(self._synth_status)
        root.addWidget(body)
        return card

    def _build_led_card(self) -> Card:
        card = Card()
        root = QVBoxLayout(card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        head = QWidget()
        hl = QVBoxLayout(head)
        hl.setContentsMargins(18, 14, 18, 0)
        hl.setSpacing(3)
        hl.addWidget(make_label("LED 指示", 14, QFont.Weight.DemiBold, spacing=0.2))
        hl.addWidget(make_label("和弦音高类映射到数字行 1–= (C–B)", 11, QFont.Weight.Normal, theme.MUTED))
        root.addWidget(head)
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(18, 10, 18, 14)
        bl.setSpacing(10)
        row = QHBoxLayout()
        row.setSpacing(10)
        self._led_btn = TogglePill("同步到键盘 LED")
        self._led_btn.setChecked(True)
        self._led_btn.toggled.connect(self._on_led_toggled)
        row.addWidget(self._led_btn)
        row.addStretch(1)
        self._led_group = QButtonGroup(self)
        self._led_group.setExclusive(True)
        for i, (color, rgb) in enumerate(LED_COLORS):
            sw = ColorSwatch(color)
            self._led_group.addButton(sw, i)
            row.addWidget(sw)
            if i == 0:
                sw.setChecked(True)
        self._led_group.idClicked.connect(self._on_led_color_clicked)
        bl.addLayout(row)
        self._led_status = make_label("当前点亮: 无", 11, QFont.Weight.Normal, theme.MUTED)
        bl.addWidget(self._led_status)
        root.addWidget(body)
        return card

    def _build_current_card(self) -> Card:
        card = Card()
        root = QVBoxLayout(card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        head = QWidget()
        hl = QVBoxLayout(head)
        hl.setContentsMargins(18, 14, 18, 0)
        hl.setSpacing(3)
        hl.addWidget(make_label("当前和弦", 14, QFont.Weight.DemiBold, spacing=0.2))
        hl.addWidget(make_label("最近触发的和弦与音名", 11, QFont.Weight.Normal, theme.MUTED))
        root.addWidget(head)
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(18, 10, 18, 14)
        bl.setSpacing(4)
        self._cur_name = make_label("—", 24, QFont.Weight.DemiBold, theme.TEXT, spacing=0.2)
        bl.addWidget(self._cur_name)
        self._cur_notes = make_label("尚未触发和弦", 11.5, QFont.Weight.Normal, theme.SECONDARY)
        bl.addWidget(self._cur_notes)
        self._cur_label = make_label("", 11, QFont.Weight.Normal, theme.ACCENT)
        bl.addWidget(self._cur_label)
        root.addWidget(body)
        return card

    # ---------- 和弦 / 钢琴 ----------
    def _on_instrument_changed(self, key: str):
        self._instrument = key
        if key == "piano":
            self._stop_notes(clear_led=True, clear_preview=True)
            self._pads_wrap.setVisible(False)
            self._piano_wrap.setVisible(True)
            self._piano.set_base(self._root_pc, self._octave)
            self._chord_hint.setText("钢琴模式：点击琴键，或用 A S D F G H J K L ; ' 弹白键、W E T Y U O P 弹黑键；Z/X 切换八度")
        else:
            self._piano.release_all()
            self._piano_codes.clear()
            self._stop_notes(clear_led=True, clear_preview=True)
            self._piano_wrap.setVisible(False)
            self._pads_wrap.setVisible(True)
            self._chord_hint.setText("按数字行 1–= 或 Q–] 触发 12 个和弦垫；数字行同时对应 C–B 音高类 LED")

    def _rebuild_chords(self):
        self._diatonic = midi_mod.diatonic_chords(self._root_pc, self._scale, self._octave, self._inversion)
        chords = midi_mod.all_pad_chords(self._root_pc, self._scale, self._octave, self._inversion)
        for pad, chord in zip(self._pads, chords):
            pad.set_chord(chord)
        scale_name = "大调" if self._scale == "major" else "小调"
        self._key_chip.setText('<b style="color:#eafcff">%s %s</b>' % (midi_mod.NOTE_NAMES[self._root_pc], scale_name))
        if hasattr(self, "_piano"):
            self._piano_codes.clear()
            self._piano.set_base(self._root_pc, self._octave)

    def _on_root_changed(self, index: int):
        self._root_pc = index % 12
        self._rebuild_chords()

    def _on_scale_changed(self, key: str):
        self._scale = key
        self._rebuild_chords()

    def _on_octave_changed(self, key: str):
        self._octave = int(key)
        self._rebuild_chords()

    def _on_inversion_changed(self, key: str):
        self._inversion = int(key)
        self._rebuild_chords()

    def _on_play_mode_changed(self, key: str):
        self._play_mode = key
        if key == "chord":
            self._interval_slider.set_value(35)
        elif key == "strum":
            self._interval_slider.set_value(35)
        else:
            self._interval_slider.set_value(140)

    def _on_interval_changed(self, value: int):
        if self._play_mode == "arp":
            self._arp_ms = value
        else:
            self._strum_ms = value
        self._interval_out.setText("%dms" % value)

    def _on_hold_changed(self, value: int):
        self._hold_ms = value
        self._hold_out.setText("%dms" % value)

    # ---------- 发声 ----------
    def _note_on(self, note: int):
        if self._synth_on:
            self._synth.note_on(note, self._velocity)
        self._midi.note_on(note, self._velocity, self._channel)
        self._active_notes.add(note)

    def _note_off(self, note: int):
        self._synth.note_off(note)
        self._midi.note_off(note, self._channel)
        self._active_notes.discard(note)

    def _note_on_if(self, gen: int, note: int):
        if gen == self._gen:
            self._note_on(note)

    def _note_off_if(self, gen: int, note: int):
        if gen == self._gen:
            self._note_off(note)

    def _release_if(self, gen: int):
        if gen == self._gen:
            self._stop_notes(clear_led=True, clear_preview=True)

    def _stop_notes(self, clear_led: bool = True, clear_preview: bool = True):
        self._gen += 1
        for note in list(self._active_notes):
            self._synth.note_off(note)
            self._midi.note_off(note, self._channel)
        self._active_notes.clear()
        if clear_led:
            self._send_led(0)
            self._led_status.setText("当前点亮: 无")
        if clear_preview:
            self._update_preview(None)

    def _play_chord(self, chord: dict, hold: bool = False, duration_ms: int = None):
        self._stop_notes(clear_led=False, clear_preview=False)
        self._gen += 1
        gen = self._gen
        notes = list(chord["notes"])
        mode = self._play_mode
        interval = self._strum_ms if mode == "strum" else self._arp_ms
        total = 0
        if mode == "chord":
            for note in notes:
                self._note_on(note)
            total = 0
        elif mode == "strum":
            for i, note in enumerate(notes):
                QTimer.singleShot(i * interval, lambda n=note, g=gen: self._note_on_if(g, n))
            total = len(notes) * interval
        else:
            seq = list(notes)
            if self._arp_dir == "down":
                seq = list(reversed(seq))
            elif self._arp_dir == "updown" and len(seq) > 2:
                seq = seq + list(reversed(seq[1:-1]))
            for i, note in enumerate(seq):
                QTimer.singleShot(i * interval, lambda n=note, g=gen: self._note_on_if(g, n))
                QTimer.singleShot(i * interval + max(40, int(interval * 0.8)), lambda n=note, g=gen: self._note_off_if(g, n))
            total = len(seq) * interval
        if not hold:
            QTimer.singleShot(total + (duration_ms or self._hold_ms), lambda g=gen: self._release_if(g))
        self._current_chord = chord
        self._update_chord_display(chord)
        self._update_preview(chord)
        self._send_led(midi_mod.chord_mask(notes))
        self._led_status.setText("当前点亮: %s" % " ".join(chord["note_names"]))

    def _on_pad_pressed(self, chord: dict):
        self._play_chord(chord, hold=True)

    def _on_pad_released(self):
        self._stop_notes(clear_led=True, clear_preview=True)

    # ---------- 钢琴模式 ----------
    def _piano_note_on(self, note: int):
        self._active_notes.add(note)
        if self._synth_on:
            self._synth.note_on(note, self._velocity)
        self._midi.note_on(note, self._velocity, self._channel)
        notes = sorted(self._active_notes)
        names = [midi_mod.midi_note_name(n) for n in notes]
        self._cur_name.setText(" + ".join(names))
        self._cur_notes.setText("钢琴模式 · 八度 %d" % self._octave)
        self._cur_label.setText("点击或键盘弹奏 · Z/X 切换八度")
        self._update_preview({"notes": notes})
        self._send_led(midi_mod.chord_mask(notes))
        self._led_status.setText("当前点亮: %s" % " ".join(names))

    def _piano_note_off(self, note: int):
        if note in self._active_notes:
            self._synth.note_off(note)
            self._midi.note_off(note, self._channel)
            self._active_notes.discard(note)
        if not self._active_notes:
            self._send_led(0)
            self._led_status.setText("当前点亮: 无")
            self._update_preview(None)
            self._cur_name.setText("—")
            self._cur_notes.setText("尚未触发音符")
            self._cur_label.setText("")
        else:
            notes = sorted(self._active_notes)
            names = [midi_mod.midi_note_name(n) for n in notes]
            self._cur_name.setText(" + ".join(names))
            self._cur_notes.setText("钢琴模式 · 八度 %d" % self._octave)
            self._update_preview({"notes": notes})
            self._send_led(midi_mod.chord_mask(notes))

    def _shift_octave(self, delta: int):
        octave = max(3, min(5, self._octave + delta))
        if octave == self._octave:
            return
        self._piano_codes.clear()
        self._piano.release_all()
        self._octave = octave
        self._octave_seg.set_current(str(octave))
        self._rebuild_chords()

    def handle_key(self, code: str, pressed: bool, repeat: bool = False):
        """物理键盘 / 本机按键:和弦模式下 1–=/Q–] 触发 12 个和弦;钢琴模式下按 autopiano 键位弹奏。"""
        if not self.isVisible():
            return
        self.keyboard.flash_key(code)
        if self._instrument == "piano":
            if pressed:
                if repeat:
                    return
                if code == "KeyZ":
                    self._shift_octave(-1)
                    return
                if code == "KeyX":
                    self._shift_octave(1)
                    return
                if code in self._piano_codes:
                    return
                note = self._piano.code_to_note(code)
                if note is None:
                    return
                self._piano_codes[code] = note
                self._piano.press_note(note)
            else:
                note = self._piano_codes.pop(code, None)
                if note is not None:
                    self._piano.release_note(note)
            return
        idx = self._key_to_pad.get(code)
        if idx is None:
            return
        if pressed:
            if repeat or code in self._held_codes:
                return
            self._held_codes.add(code)
            self._pads[idx].setDown(True)
            self._on_pad_pressed(self._pads[idx].chord)
        else:
            if code not in self._held_codes:
                return
            self._held_codes.discard(code)
            self._pads[idx].setDown(False)
            if not self._held_codes:
                self._on_pad_released()

    def handle_matrix_key(self, index: int, pressed: int):
        code = MATRIX_TO_CODE.get(index)
        if code:
            self.handle_key(code, bool(pressed))

    def _update_chord_display(self, chord: dict):
        self._cur_name.setText(chord["name"])
        self._cur_notes.setText(" · ".join(chord["note_names"]))
        self._cur_label.setText("%s · %s" % (chord.get("degree", ""), chord.get("label", "")))

    # ---------- LED / 预览 ----------
    def _send_led(self, mask: int):
        if not self._led_sync or self._link is None or not self._link.is_connected():
            return
        if mask:
            r, g, b = self._led_color
            self._link.send("L midi %d %d %d %d" % (int(mask), r, g, b))
        else:
            self._link.send("L leds 0")

    def _on_led_toggled(self, checked: bool):
        self._led_sync = checked
        if not checked:
            if self._link is not None and self._link.is_connected():
                self._link.send("L restore")
        elif self._current_chord is not None:
            self._send_led(midi_mod.chord_mask(self._current_chord["notes"]))

    def _on_led_color_clicked(self, idx: int):
        self._led_color = LED_COLORS[idx][1]
        if self._current_chord is not None:
            self._send_led(midi_mod.chord_mask(self._current_chord["notes"]))

    def _update_preview(self, chord: dict):
        pcs = {n % 12 for n in chord["notes"]} if chord else set()
        colors = {}
        for i, key in enumerate(ALL_KEYS):
            if 1 <= i <= 12:
                pc = i - 1
                if pc in pcs:
                    colors[key.code] = (92, 225, 230)
                else:
                    colors[key.code] = light_mod.hsv_to_rgb(pc * 255 // 12, 200, 55)
            else:
                colors[key.code] = (0, 0, 0)
        self.keyboard.set_key_colors(colors)

    # ---------- 序列器 ----------
    def _seq_interval_ms(self) -> int:
        return max(60, int(60000.0 / max(1, self._bpm) * self._beats))

    def _on_seq_toggle(self):
        if self._seq_running:
            self._stop_sequence()
        else:
            if all(step is None for step in self._steps):
                self._on_progression_apply()
            self._seq_running = True
            self._seq_index = 0
            self._seq_timer.start(self._seq_interval_ms())
            self._seq_btn.setText("■ 停止")
            self._seq_chip.setText('<span style="color:#5ce1e6">●</span> 播放中')
            self._seq_tick()

    def _stop_sequence(self):
        self._seq_timer.stop()
        self._seq_running = False
        self._playing_step = -1
        self._seq_btn.setText("▶ 播放")
        self._seq_chip.setText('<span style="color:#7c8699">●</span> 停止')
        self._stop_notes(clear_led=True, clear_preview=True)
        self._update_slots()

    def _seq_tick(self):
        if not self._seq_running:
            return
        if all(step is None for step in self._steps):
            self._stop_sequence()
            return
        step = self._steps[self._seq_index]
        self._playing_step = self._seq_index
        self._update_slots()
        if step is not None:
            self._play_chord(step, hold=False, duration_ms=int(self._seq_interval_ms() * 0.9))
        self._seq_index = (self._seq_index + 1) % len(self._steps)

    def _on_bpm_changed(self, value: int):
        self._bpm = value
        self._bpm_out.setText(str(value))
        if self._seq_running:
            self._seq_timer.setInterval(self._seq_interval_ms())

    def _on_beats_changed(self, key: str):
        self._beats = int(key)
        if self._seq_running:
            self._seq_timer.setInterval(self._seq_interval_ms())

    def _on_progression_apply(self):
        idx = self._prog_combo.currentIndex()
        if idx < 0 or idx >= len(midi_mod.PROGRESSIONS):
            return
        degrees = midi_mod.PROGRESSIONS[idx][1]
        chords = self._diatonic
        steps = [chords[d % len(chords)] for d in degrees]
        self._steps = (steps + [None] * 8)[:8]
        self._update_slots()

    def _on_assign_step(self):
        if self._current_chord is None:
            self._seq_hint.setText("先按一个和弦垫试听，再写入选中步")
            return
        self._steps[self._selected_step] = self._current_chord
        self._update_slots()
        self._seq_hint.setText("已写入第 %d 步: %s" % (self._selected_step + 1, self._current_chord["name"]))

    def _on_clear_steps(self):
        if self._seq_running:
            self._stop_sequence()
        self._steps = [None] * 8
        self._update_slots()

    def _on_step_clicked(self, idx: int):
        self._selected_step = idx
        self._update_slots()

    def _update_slots(self):
        for i, slot in enumerate(self._slots):
            slot.set_state(self._steps[i], i == self._selected_step, i == self._playing_step)

    # ---------- MIDI 输出 ----------
    def _refresh_ports(self):
        current = self._port_combo.currentText()
        self._port_combo.blockSignals(True)
        self._port_combo.clear()
        self._port_combo.addItem("虚拟端口 M60 Studio")
        for name in midi_mod.MidiOutput.list_ports():
            self._port_combo.addItem(name)
        idx = self._port_combo.findText(current)
        self._port_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self._port_combo.blockSignals(False)

    def _connect_virtual(self):
        try:
            self._midi.open("M60 Studio", virtual=True)
            self._midi_status.setText("已连接: M60 Studio (虚拟)")
            self._midi_chip.setText('<span style="color:#34d399">●</span> MIDI 已连接')
        except Exception as exc:  # noqa: BLE001
            self._midi_status.setText("连接失败: %s" % str(exc)[:36])
            self._midi_chip.setText('<span style="color:#7c8699">●</span> MIDI 未连接')

    def _on_connect_clicked(self):
        idx = self._port_combo.currentIndex()
        if idx <= 0:
            self._connect_virtual()
            return
        name = self._port_combo.currentText()
        try:
            self._midi.open(name, virtual=False)
            self._midi_status.setText("已连接: %s" % name[:24])
            self._midi_chip.setText('<span style="color:#34d399">●</span> MIDI 已连接')
        except Exception as exc:  # noqa: BLE001
            self._midi_status.setText("连接失败: %s" % str(exc)[:36])
            self._midi_chip.setText('<span style="color:#7c8699">●</span> MIDI 未连接')

    def _on_velocity_changed(self, value: int):
        self._velocity = value
        self._vel_out.setText(str(value))

    def _on_all_notes_off(self):
        self._piano.release_all()
        self._piano_codes.clear()
        self._held_codes.clear()
        self._stop_notes(clear_led=True, clear_preview=True)
        self._synth.all_notes_off()
        self._midi.all_notes_off(self._channel)

    def _on_synth_toggled(self, checked: bool):
        self._synth_on = checked
        if not checked:
            self._synth.all_notes_off()

    def _on_synth_volume(self, value: int):
        self._synth.set_master(value / 100.0)
        self._vol_out.setText("%d%%" % value)

    # ---------- 设备 ----------
    def set_link(self, link):
        self._link = link

    def on_leave(self):
        if self._seq_running:
            self._stop_sequence()
        self._piano.release_all()
        self._piano_codes.clear()
        self._held_codes.clear()
        self._stop_notes(clear_led=True, clear_preview=True)
        if self._link is not None and self._link.is_connected():
            self._link.send("L restore")

    def shutdown(self):
        self._seq_timer.stop()
        self._stop_notes(clear_led=True, clear_preview=False)
        if self._link is not None and self._link.is_connected():
            self._link.send("L restore")
        self._synth.shutdown()
        self._midi.close()
