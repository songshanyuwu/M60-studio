# -*- coding: utf-8 -*-
"""LED 小游戏页(M4):11 款 LED 小游戏,键盘 LED 与桌面预览同步。"""
from __future__ import annotations

import random
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPen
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
from ..core import games as game_mod
from ..core.stats import MATRIX_TO_CODE
from ..keyboard_layout import ALL_KEYS
from ..widgets.common import (Card, Chip, TinyButton, font, make_label, rounded_path,
                              style_scroll)
from ..widgets.keyboard import KeyboardWidget


class MiniStat(QWidget):
    def __init__(self, label: str, value: str = "—", parent=None):
        super().__init__(parent)
        self._label = label
        self._value = value
        self.setFixedHeight(58)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_value(self, value: str):
        self._value = value
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = rounded_path(r, 12)
        g = QLinearGradient(0, 0, 0, self.height())
        g.setColorAt(0.0, theme.soft(11))
        g.setColorAt(1.0, theme.soft(4))
        p.fillPath(path, QBrush(g))
        p.setPen(QPen(theme.soft(19), 1))
        p.drawPath(path)
        p.setFont(font(10.5))
        p.setPen(QColor(theme.MUTED))
        p.drawText(QPointF(14, 20), self._label)
        p.setFont(font(18, QFont.Weight.DemiBold, spacing=-0.2))
        p.setPen(QColor(theme.TEXT))
        p.drawText(QPointF(14, 45), self._value)


class GameButton(QAbstractButton):
    def __init__(self, game: dict, parent=None):
        super().__init__(parent)
        self.game = game
        self.best_text = ""
        self.setCheckable(True)
        self.setFixedHeight(52)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_best(self, text: str):
        self.best_text = text
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w, h = self.width(), self.height()
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        on = self.isChecked()
        hover = self.underMouse()
        path = rounded_path(r, 11)
        g = QLinearGradient(0, 0, 0, h)
        if on:
            g.setColorAt(0.0, theme.accent_alpha(40))
            g.setColorAt(1.0, theme.accent_alpha(14))
            p.setPen(QPen(theme.accent_alpha(150), 1))
        else:
            g.setColorAt(0.0, theme.soft(14 if hover else 9))
            g.setColorAt(1.0, theme.soft(5 if hover else 3))
            p.setPen(QPen(theme.soft(40 if hover else 19), 1))
        p.fillPath(path, QBrush(g))
        p.drawPath(path)
        p.setFont(font(13, QFont.Weight.DemiBold, spacing=0.2))
        p.setPen(QColor(theme.STRONG) if on else QColor(theme.TEXT))
        p.drawText(QPointF(12, 23), self.game["name"])
        p.setFont(font(10.5))
        p.setPen(QColor(theme.MUTED))
        p.drawText(QPointF(12, 43), self.game["desc"])
        if self.best_text:
            p.setFont(font(10, QFont.Weight.Medium))
            p.setPen(QColor(theme.ACCENT) if on else QColor(theme.MUTED2))
            fm = QFontMetricsF(p.font())
            p.drawText(QPointF(w - 12 - fm.horizontalAdvance(self.best_text), 23), self.best_text)


class GamesPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._link = None
        self._scores = game_mod.ScoreStore()
        self._game = "whack"
        self._running = False
        self._state = "idle"
        self._score = 0
        self._level = 1
        self._lives = 3
        self._message = "选择游戏后点击「开始游戏」"
        self._frame = {}
        self._last_sent = None
        self._held = set()

        self._mole = None
        self._deadline = 0.0
        self._flash_until = 0.0
        self._flash_next = ""
        self._seq = []
        self._seq_show_index = 0
        self._seq_next_time = 0.0
        self._seq_input_index = 0
        self._input_flash_until = 0.0
        self._reaction_key = None
        self._reaction_start = 0.0
        self._wait_until = 0.0

        self._combo_key = None
        self._combo_end = 0.0
        self._combo_flash_until = 0.0
        self._combo_next_time = 0.0
        self._rhythm_target = None
        self._rhythm_beat_time = 0.0
        self._rhythm_next_beat = 0.0
        self._rhythm_beat_index = 0
        self._rhythm_total = 20
        self._rhythm_pressed = False
        self._rhythm_misses = 0
        self._memory_pattern = []
        self._memory_input = set()
        self._memory_phase = "idle"
        self._memory_show_until = 0.0
        self._memory_deadline = 0.0
        self._memory_next_time = 0.0
        self._count_n = 0
        self._count_round = 0
        self._count_phase = "idle"
        self._count_show_until = 0.0
        self._count_deadline = 0.0
        self._count_next_time = 0.0
        self._odd_odd = 0
        self._odd_deadline = 0.0
        self._odd_next_time = 0.0
        self._multi_targets = set()
        self._multi_hit = set()
        self._multi_end = 0.0
        self._multi_next_time = 0.0
        self._lightsout_cells = set()
        self._lightsout_moves = 0
        self._lightsout_deadline = 0.0
        self._race_key = None
        self._race_round = 0
        self._race_start = 0.0
        self._race_total_ms = 0
        self._race_deadline = 0.0

        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(40)
        self._tick_timer.timeout.connect(self._on_tick)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 22, 24, 24)
        root.setSpacing(16)
        root.addWidget(self._build_topbar())

        grid = QHBoxLayout()
        grid.setSpacing(16)
        left = QVBoxLayout()
        left.setSpacing(16)
        left.addWidget(self._build_screen_card())
        left.addStretch(1)
        grid.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(16)
        self._select_card = self._build_select_card()
        self._select_card.setFixedWidth(318)
        right.addWidget(self._select_card)
        self._howto_card = self._build_howto_card()
        self._howto_card.setFixedWidth(318)
        right.addWidget(self._howto_card)
        right.addStretch(1)
        grid.addLayout(right)
        root.addLayout(grid, 1)

        self._select_game("whack")
        self._update_ui()

    # ---------- 构建 ----------
    def _build_topbar(self) -> QWidget:
        bar = QWidget()
        hl = QHBoxLayout(bar)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(12)
        titles = QVBoxLayout()
        titles.setSpacing(5)
        titles.addWidget(make_label("LED 游戏", 22, QFont.Weight.DemiBold, spacing=0.2))
        titles.addWidget(make_label(
            "11 款 LED 小游戏 · 按键与 64 颗 LED 实时互动",
            12, QFont.Weight.Normal, theme.MUTED,
        ))
        hl.addLayout(titles)
        hl.addStretch(1)
        self._status_chip = Chip('<span style="color:#7c8699">●</span> 待开始')
        hl.addWidget(self._status_chip)
        return bar

    def _build_screen_card(self) -> Card:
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
        titles.addWidget(make_label("游戏画面", 14, QFont.Weight.DemiBold, spacing=0.2))
        titles.addWidget(make_label("键盘 LED 与桌面预览同步", 11, QFont.Weight.Normal, theme.MUTED))
        hl.addLayout(titles)
        hl.addStretch(1)
        self._game_chip = Chip('<b style="color:#eafcff">打地鼠</b>')
        hl.addWidget(self._game_chip)
        root.addWidget(head)

        stats_wrap = QWidget()
        sl = QHBoxLayout(stats_wrap)
        sl.setContentsMargins(18, 10, 18, 0)
        sl.setSpacing(10)
        self._score_stat = MiniStat("得分", "0")
        self._level_stat = MiniStat("等级 / 回合", "1")
        self._best_stat = MiniStat("最高分", "—")
        for w in (self._score_stat, self._level_stat, self._best_stat):
            sl.addWidget(w, 1)
        root.addWidget(stats_wrap)

        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(18, 12, 18, 4)
        self.keyboard = KeyboardWidget()
        wl.addWidget(self.keyboard)
        root.addWidget(wrap)

        foot = QWidget()
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(18, 8, 18, 14)
        fl.setSpacing(12)
        self._message_label = make_label(self._message, 13, QFont.Weight.DemiBold, theme.STRONG)
        fl.addWidget(self._message_label)
        fl.addStretch(1)
        fl.addWidget(make_label("游戏过程中键盘 LED 会点亮对应按键", 11, QFont.Weight.Normal, theme.MUTED2))
        root.addWidget(foot)
        return card

    def _build_select_card(self) -> Card:
        card = Card()
        root = QVBoxLayout(card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        head = QWidget()
        hl = QVBoxLayout(head)
        hl.setContentsMargins(18, 14, 18, 0)
        hl.setSpacing(3)
        hl.addWidget(make_label("选择游戏", 14, QFont.Weight.DemiBold, spacing=0.2))
        hl.addWidget(make_label("共 11 款 · 滚动选择，再点击开始", 11, QFont.Weight.Normal, theme.MUTED))
        root.addWidget(head)

        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(18, 10, 18, 14)
        bl.setSpacing(8)
        self._game_group = QButtonGroup(self)
        self._game_group.setExclusive(True)
        self._game_buttons = {}
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        style_scroll(scroll)
        inner = QWidget()
        inner.setStyleSheet("background: transparent;")
        il = QVBoxLayout(inner)
        il.setContentsMargins(0, 0, 4, 0)
        il.setSpacing(8)
        for i, game in enumerate(game_mod.GAMES):
            btn = GameButton(game)
            self._game_group.addButton(btn, i)
            self._game_buttons[game["key"]] = btn
            btn.clicked.connect(lambda checked=False, k=game["key"]: self._select_game(k))
            il.addWidget(btn)
        il.addStretch(1)
        scroll.setWidget(inner)
        scroll.setFixedHeight(360)
        bl.addWidget(scroll)
        row = QHBoxLayout()
        row.setSpacing(8)
        self._start_btn = TinyButton("开始游戏")
        self._start_btn.clicked.connect(self._start_game)
        row.addWidget(self._start_btn)
        self._stop_btn = TinyButton("停止")
        self._stop_btn.clicked.connect(self._stop_game)
        row.addWidget(self._stop_btn)
        row.addStretch(1)
        bl.addLayout(row)
        root.addWidget(body)
        return card

    def _build_howto_card(self) -> Card:
        card = Card()
        root = QVBoxLayout(card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        head = QWidget()
        hl = QVBoxLayout(head)
        hl.setContentsMargins(18, 14, 18, 0)
        hl.setSpacing(3)
        hl.addWidget(make_label("玩法说明", 14, QFont.Weight.DemiBold, spacing=0.2))
        hl.addWidget(make_label("按键与 LED 提示", 11, QFont.Weight.Normal, theme.MUTED))
        root.addWidget(head)
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(18, 10, 18, 14)
        bl.setSpacing(8)
        self._howto_label = make_label("", 11.5, QFont.Weight.Normal, theme.SECONDARY)
        self._howto_label.setWordWrap(True)
        bl.addWidget(self._howto_label)
        self._best_label = make_label("", 11, QFont.Weight.Normal, theme.ACCENT)
        bl.addWidget(self._best_label)
        root.addWidget(body)
        return card

    # ---------- 选择与状态 ----------
    def _select_game(self, key: str):
        if self._running:
            self._stop_game()
        self._game = key
        btn = self._game_buttons.get(key)
        if btn is not None and not btn.isChecked():
            btn.setChecked(True)
        self._score = 0
        self._level = 1
        self._lives = 3
        self._state = "idle"
        self._race_round = 0
        self._race_total_ms = 0
        self._lightsout_moves = 0
        self._lightsout_cells = set()
        self._message = "点击「开始游戏」"
        self._clear_frame()
        self._update_ui()

    def _update_ui(self):
        game = game_mod.game_meta(self._game)
        self._game_chip.setText('<b style="color:#eafcff">%s</b>' % game["name"])
        self._howto_label.setText(game["howto"])
        best = self._scores.best(self._game)
        lower = game_mod.lower_is_better(self._game)
        if self._game == "reaction":
            self._best_stat.set_value("%d ms" % best if best is not None else "—")
            self._score_stat.set_value("%d ms" % self._score if self._score else "—")
            self._level_stat.set_value("—")
            best_text = "最佳 %d ms" % best if best is not None else ""
        elif self._game == "race":
            self._best_stat.set_value("%d ms" % best if best is not None else "—")
            self._score_stat.set_value("%d ms" % self._score if self._score else "—")
            self._level_stat.set_value("%d/10" % min(self._race_round, 10))
            best_text = "最佳 %d ms" % best if best is not None else ""
        elif self._game == "lightsout":
            self._best_stat.set_value(str(best) if best is not None else "—")
            self._score_stat.set_value(str(self._score))
            self._level_stat.set_value("%d 步" % self._lightsout_moves)
            best_text = "最高 %d" % best if best is not None else ""
        else:
            self._best_stat.set_value(str(best) if best is not None else "—")
            self._score_stat.set_value(str(self._score))
            self._level_stat.set_value(str(self._level))
            best_text = "最高 %d" % best if best is not None else ""
        for key, btn in self._game_buttons.items():
            b = self._scores.best(key)
            if b is None:
                btn.set_best("")
            elif game_mod.lower_is_better(key):
                btn.set_best("最佳 %d ms" % b)
            else:
                btn.set_best("最高 %d" % b)
        self._best_label.setText(best_text)
        self._message_label.setText(self._message)
        if self._running:
            self._status_chip.setText('<span style="color:#5ce1e6">●</span> 进行中')
        elif self._state == "over":
            self._status_chip.setText('<span style="color:#ffb39d">●</span> 已结束')
        else:
            self._status_chip.setText('<span style="color:#7c8699">●</span> 待开始')

    # ---------- LED 帧 ----------
    def _set_frame(self, colors: dict):
        self._frame = dict(colors)
        all_colors = {k.code: (0, 0, 0) for k in ALL_KEYS}
        all_colors.update(colors)
        self.keyboard.set_key_colors(all_colors)
        self._send_frame()

    def _clear_frame(self):
        self._frame = {}
        self.keyboard.set_key_colors({k.code: (0, 0, 0) for k in ALL_KEYS})
        self._last_sent = None
        if self._link is not None and self._link.is_connected():
            self._link.send("L leds 0")

    def _send_frame(self):
        if self._link is None or not self._link.is_connected():
            return
        leds = []
        for code, rgb in self._frame.items():
            if rgb[0] or rgb[1] or rgb[2]:
                idx = game_mod.key_index(code)
                if idx >= 0:
                    leds.append((idx, rgb[0], rgb[1], rgb[2]))
        key = tuple(leds)
        if key == self._last_sent:
            return
        self._last_sent = key
        if not leds:
            self._link.send("L leds 0")
            return
        parts = ["L leds", str(len(leds))]
        for idx, r, g, b in leds:
            parts += [str(idx), str(r), str(g), str(b)]
        self._link.send(" ".join(parts))

    def _restore_leds(self):
        self._frame = {}
        self._last_sent = None
        self.keyboard.set_key_colors({k.code: (0, 0, 0) for k in ALL_KEYS})
        if self._link is not None and self._link.is_connected():
            self._link.send("L restore")

    # ---------- 游戏流程 ----------
    def _start_game(self):
        self._tick_timer.stop()
        self._running = True
        self._score = 0
        self._level = 1
        self._lives = 3
        self._held.clear()
        self._last_sent = None
        self._state = "playing"
        if self._game == "whack":
            self._mole = None
            self._message = "准备…"
            self._spawn_mole()
        elif self._game == "simon":
            self._seq = [random.randrange(4)]
            self._level = 1
            self._start_simon_show()
        elif self._game == "reaction":
            self._state = "waiting"
            self._wait_until = time.monotonic() + random.uniform(1.5, 3.5)
            self._message = "等待 LED 亮起…"
            self._set_frame({})
        elif self._game == "combo":
            self._start_combo()
        elif self._game == "rhythm":
            self._start_rhythm()
        elif self._game == "memory":
            self._start_memory()
        elif self._game == "count":
            self._start_count()
        elif self._game == "odd":
            self._start_odd()
        elif self._game == "multi":
            self._start_multi()
        elif self._game == "lightsout":
            self._start_lightsout()
        else:
            self._start_race()
        self._tick_timer.start()
        self._update_ui()

    def _stop_game(self):
        self._tick_timer.stop()
        self._running = False
        self._state = "idle"
        self._message = "已停止"
        self._restore_leds()
        self._update_ui()

    def _game_over(self, message: str):
        self._tick_timer.stop()
        self._running = False
        self._state = "over"
        self._message = message
        if game_mod.lower_is_better(self._game):
            if self._score:
                self._scores.update(self._game, self._score, higher_is_better=False)
        elif self._score > 0 or self._game not in ("lightsout",):
            self._scores.update(self._game, self._score, higher_is_better=True)
        self._restore_leds()
        self._update_ui()

    # ---------- 打地鼠 ----------
    def _spawn_mole(self):
        choices = [k for k in game_mod.WHACK_KEYS if k != self._mole]
        self._mole = random.choice(choices)
        duration = max(0.45, 1.15 - (self._level - 1) * 0.08)
        self._deadline = time.monotonic() + duration
        self._state = "playing"
        self._message = "敲它！"
        self._set_frame({self._mole: game_mod.COLOR_GREEN})
        self._update_ui()

    def _whack_hit(self):
        self._score += 1
        self._level = 1 + self._score // 5
        self._state = "flash"
        self._flash_until = time.monotonic() + 0.12
        self._flash_next = "spawn"
        self._message = "命中！"
        self._set_frame({self._mole: game_mod.COLOR_CYAN})
        self._update_ui()

    def _whack_miss(self):
        self._lives -= 1
        if self._lives <= 0:
            self._game_over("游戏结束 · 得分 %d" % self._score)
            return
        self._state = "flash"
        self._flash_until = time.monotonic() + 0.3
        self._flash_next = "spawn"
        self._message = "错过了！剩余 %d 条命" % self._lives
        self._set_frame({self._mole: game_mod.COLOR_RED})
        self._update_ui()

    # ---------- Simon Says ----------
    def _simon_dim_frame(self):
        return {
            code: tuple(int(c * 0.16) for c in game_mod.SIMON_COLORS[i])
            for i, code in enumerate(game_mod.SIMON_KEYS)
        }

    def _start_simon_show(self):
        self._state = "showing"
        self._seq_show_index = 0
        self._seq_next_time = time.monotonic() + 0.5
        self._message = "注意看…"
        self._set_frame(self._simon_dim_frame())
        self._update_ui()

    def _simon_press(self, pad: int):
        now = time.monotonic()
        if pad == self._seq[self._seq_input_index]:
            frame = self._simon_dim_frame()
            frame[game_mod.SIMON_KEYS[pad]] = game_mod.SIMON_COLORS[pad]
            self._set_frame(frame)
            self._input_flash_until = now + 0.16
            self._seq_input_index += 1
            if self._seq_input_index >= len(self._seq):
                self._score += len(self._seq)
                self._level = len(self._seq)
                self._state = "flash"
                self._flash_until = now + 0.55
                self._flash_next = "simon_next"
                self._message = "正确！准备下一轮…"
                self._update_ui()
            else:
                self._message = "继续… (%d/%d)" % (self._seq_input_index, len(self._seq))
                self._update_ui()
        else:
            self._game_over("按错了！得分 %d" % self._score)

    # ---------- 反应速度 ----------
    def _reaction_press(self, code: str):
        now = time.monotonic()
        if self._state == "waiting":
            self._game_over("抢跑了！")
        elif self._state == "go":
            if code == self._reaction_key:
                ms = max(1, int((now - self._reaction_start) * 1000))
                self._score = ms
                self._game_over("反应 %d ms" % ms)
            else:
                self._game_over("按错键了！")

    # ---------- 极速连击 ----------
    def _start_combo(self):
        now = time.monotonic()
        self._combo_end = now + 30.0
        self._combo_key = None
        self._combo_flash_until = 0.0
        self._combo_next_time = now
        self._level = 1
        self._message = "30 秒连击开始！"
        self._spawn_combo()

    def _spawn_combo(self):
        choices = [k for k in game_mod.COMBO_KEYS if k != self._combo_key]
        self._combo_key = random.choice(choices)
        self._state = "playing"
        self._message = "连击 %d · 敲它！" % self._level
        self._set_frame({self._combo_key: game_mod.COLOR_GREEN})
        self._update_ui()

    def _combo_hit(self):
        now = time.monotonic()
        self._score += 1
        self._level += 1
        self._state = "flash"
        self._combo_flash_until = now + 0.08
        self._combo_next_time = now + 0.08
        self._message = "命中！连击 %d" % self._level
        self._set_frame({self._combo_key: game_mod.COLOR_CYAN})
        self._update_ui()

    def _combo_miss(self):
        now = time.monotonic()
        self._lives -= 1
        if self._lives <= 0:
            self._game_over("游戏结束 · 得分 %d" % self._score)
            return
        self._state = "flash"
        self._combo_flash_until = now + 0.18
        self._combo_next_time = now + 0.18
        self._message = "按错了！剩余 %d 条命" % self._lives
        self._set_frame({self._combo_key: game_mod.COLOR_RED})
        self._update_ui()

    def _combo_press(self, code: str):
        if self._state == "playing" and code == self._combo_key:
            self._combo_hit()
        elif self._state == "playing":
            self._combo_miss()

    # ---------- 节奏点击 ----------
    def _start_rhythm(self):
        now = time.monotonic()
        self._rhythm_beat_index = 0
        self._rhythm_total = 20
        self._rhythm_misses = 0
        self._rhythm_target = None
        self._rhythm_pressed = False
        self._rhythm_next_beat = now + 1.0
        self._level = 0
        self._state = "waiting"
        self._message = "准备… 跟随节拍"
        self._set_frame({})
        self._update_ui()

    def _rhythm_next(self):
        now = time.monotonic()
        if self._rhythm_beat_index >= self._rhythm_total:
            self._game_over("完成 20 拍 · 命中 %d" % self._score)
            return
        choices = [k for k in game_mod.RHYTHM_KEYS if k != self._rhythm_target]
        self._rhythm_target = random.choice(choices)
        self._rhythm_beat_time = now
        self._rhythm_next_beat = now + 0.75
        self._rhythm_pressed = False
        self._state = "beat"
        self._level = self._rhythm_beat_index + 1
        self._message = "第 %d/20 拍 · 按！" % self._level
        self._set_frame({self._rhythm_target: game_mod.COLOR_GREEN})
        self._update_ui()

    def _rhythm_miss(self, message: str = "错过！"):
        self._rhythm_misses += 1
        if self._rhythm_misses >= 3:
            self._game_over("%s 命中 %d" % (message, self._score))
            return
        self._rhythm_beat_index += 1
        self._state = "waiting"
        self._rhythm_target = None
        self._message = "%s 剩余 %d 条命" % (message, 3 - self._rhythm_misses)
        self._set_frame({})
        self._update_ui()

    def _rhythm_press(self, code: str):
        if self._state == "beat" and not self._rhythm_pressed:
            if code == self._rhythm_target:
                self._rhythm_pressed = True
                self._score += 1
                self._state = "hit"
                self._message = "命中！"
                self._set_frame({self._rhythm_target: game_mod.COLOR_CYAN})
                self._update_ui()
            else:
                self._rhythm_miss("按错了！")

    # ---------- 灯阵记忆 ----------
    def _start_memory(self):
        now = time.monotonic()
        self._level = 2
        self._memory_pattern = random.sample(game_mod.GRID_KEYS, 2)
        self._memory_input = set()
        self._memory_phase = "showing"
        self._memory_show_until = now + 1.3
        self._state = "showing"
        self._message = "记住亮起的键…"
        self._set_frame({k: game_mod.COLOR_CYAN for k in self._memory_pattern})
        self._update_ui()

    def _memory_press(self, code: str):
        if self._memory_phase != "input":
            return
        if code not in self._memory_pattern:
            self._game_over("按错了！记住 %d 个" % self._score)
            return
        if code in self._memory_input:
            return
        self._memory_input.add(code)
        if len(self._memory_input) >= len(self._memory_pattern):
            now = time.monotonic()
            self._score += len(self._memory_pattern)
            self._memory_phase = "flash"
            self._memory_next_time = now + 0.5
            self._state = "flash"
            self._message = "正确！准备下一轮…"
            self._set_frame({k: game_mod.COLOR_GREEN for k in self._memory_pattern})
            self._update_ui()
        else:
            self._message = "继续… (%d/%d)" % (len(self._memory_input), len(self._memory_pattern))
            self._set_frame({k: game_mod.COLOR_GREEN for k in self._memory_input})
            self._update_ui()

    # ---------- 数灯 ----------
    def _start_count(self):
        self._count_round = 1
        self._count_phase = "idle"
        self._count_next_time = 0.0
        self._start_count_round()

    def _start_count_round(self):
        now = time.monotonic()
        if self._count_round > 10:
            self._game_over("完成 10 轮 · 答对 %d" % self._score)
            return
        self._count_n = random.randint(1, 9)
        keys = random.sample(game_mod.GRID_KEYS, self._count_n)
        self._count_phase = "showing"
        self._count_show_until = now + 0.9
        self._state = "showing"
        self._level = self._count_round
        self._message = "数一数亮了几盏灯…"
        self._set_frame({k: game_mod.COLOR_CYAN for k in keys})
        self._update_ui()

    def _count_wrong(self, message: str):
        now = time.monotonic()
        self._lives -= 1
        if self._lives <= 0:
            self._game_over("%s 答对 %d" % (message, self._score))
            return
        self._count_phase = "flash"
        self._count_next_time = now + 0.5
        self._state = "flash"
        self._message = "%s 剩余 %d 条命" % (message, self._lives)
        self._set_frame({k: game_mod.COLOR_RED for k in game_mod.GRID_KEYS[:max(1, self._count_n)]})
        self._update_ui()

    def _count_press(self, code: str):
        if self._count_phase != "input" or code not in game_mod.COUNT_KEYS:
            return
        answer = int(code[-1])
        if answer == self._count_n:
            now = time.monotonic()
            self._score += 1
            self._count_phase = "flash"
            self._count_next_time = now + 0.4
            self._state = "flash"
            self._message = "答对了！"
            self._set_frame({k: game_mod.COLOR_GREEN for k in game_mod.GRID_KEYS[:self._count_n]})
            self._update_ui()
        else:
            self._count_wrong("答错了！")

    # ---------- 找不同 ----------
    def _start_odd(self):
        now = time.monotonic()
        self._odd_next_time = now
        self._state = "playing"
        self._start_odd_round()

    def _start_odd_round(self):
        now = time.monotonic()
        base, odd = random.sample(game_mod.ODD_COLORS, 2)
        self._odd_odd = random.randrange(4)
        frame = {code: base for code in game_mod.ODD_KEYS}
        frame[game_mod.ODD_KEYS[self._odd_odd]] = odd
        self._odd_deadline = now + max(0.7, 2.2 - (self._level - 1) * 0.12)
        self._state = "playing"
        self._message = "找出颜色不同的键"
        self._set_frame(frame)
        self._update_ui()

    def _odd_miss(self, message: str):
        now = time.monotonic()
        self._lives -= 1
        if self._lives <= 0:
            self._game_over("%s 得分 %d" % (message, self._score))
            return
        self._state = "flash"
        self._odd_next_time = now + 0.45
        self._message = "%s 剩余 %d 条命" % (message, self._lives)
        self._set_frame({game_mod.ODD_KEYS[self._odd_odd]: game_mod.COLOR_RED})
        self._update_ui()

    def _odd_press(self, code: str):
        if self._state != "playing" or code not in game_mod.ODD_KEYS:
            return
        idx = game_mod.ODD_KEYS.index(code)
        if idx == self._odd_odd:
            now = time.monotonic()
            self._score += 1
            self._level += 1
            self._state = "flash"
            self._odd_next_time = now + 0.35
            self._message = "答对了！"
            self._set_frame({code: game_mod.COLOR_GREEN})
            self._update_ui()
        else:
            self._odd_miss("按错了！")

    # ---------- 多目标 ----------
    def _start_multi(self):
        now = time.monotonic()
        self._multi_end = now + 30.0
        self._multi_targets = set()
        self._multi_hit = set()
        self._multi_next_time = now
        self._message = "30 秒多目标开始！"
        self._spawn_multi()

    def _spawn_multi(self):
        self._multi_targets = set(random.sample(game_mod.MULTI_KEYS, 3))
        self._multi_hit = set()
        self._state = "playing"
        self._message = "同时按下 %d 个键" % len(self._multi_targets)
        self._set_frame({k: game_mod.COLOR_GREEN for k in self._multi_targets})
        self._update_ui()

    def _multi_press(self, code: str):
        if self._state != "playing":
            return
        if code in self._multi_targets:
            if code in self._multi_hit:
                return
            self._multi_hit.add(code)
            if len(self._multi_hit) >= len(self._multi_targets):
                now = time.monotonic()
                self._score += 1
                self._level = self._score + 1
                self._state = "flash"
                self._multi_next_time = now + 0.25
                self._message = "完成一组！"
                self._set_frame({k: game_mod.COLOR_CYAN for k in self._multi_targets})
                self._update_ui()
            else:
                self._message = "已按 %d/%d" % (len(self._multi_hit), len(self._multi_targets))
                self._set_frame({k: (game_mod.COLOR_CYAN if k in self._multi_hit else game_mod.COLOR_GREEN)
                                 for k in self._multi_targets})
                self._update_ui()
        else:
            now = time.monotonic()
            self._lives -= 1
            if self._lives <= 0:
                self._game_over("按错了！完成 %d 组" % self._score)
                return
            self._state = "flash"
            self._multi_next_time = now + 0.3
            self._message = "按错了！剩余 %d 条命" % self._lives
            self._set_frame({k: game_mod.COLOR_RED for k in self._multi_targets})
            self._update_ui()

    # ---------- 灭灯 ----------
    def _start_lightsout(self):
        now = time.monotonic()
        self._lightsout_cells = set()
        self._lightsout_moves = 0
        self._lightsout_deadline = now + 60.0
        for _ in range(random.randint(3, 5)):
            self._lightsout_toggle(random.randrange(9))
        if not self._lightsout_cells:
            self._lightsout_toggle(random.randrange(9))
        self._state = "playing"
        self._message = "把所有灯熄灭 · 步数越少越好"
        self._set_frame({game_mod.GRID_KEYS[i]: game_mod.COLOR_WARM for i in self._lightsout_cells})
        self._update_ui()

    def _lightsout_toggle(self, idx: int):
        affected = {idx} | set(game_mod.GRID_NEIGHBORS.get(idx, ()))
        for j in affected:
            if j in self._lightsout_cells:
                self._lightsout_cells.discard(j)
            else:
                self._lightsout_cells.add(j)

    def _lightsout_press(self, code: str):
        if self._state != "playing" or code not in game_mod.LIGHTSOUT_KEYS:
            return
        idx = game_mod.LIGHTSOUT_KEYS.index(code)
        self._lightsout_toggle(idx)
        self._lightsout_moves += 1
        self._level = self._lightsout_moves
        if not self._lightsout_cells:
            self._score = max(0, 100 - self._lightsout_moves * 5)
            self._game_over("完成！用了 %d 步" % self._lightsout_moves)
            return
        self._message = "步数 %d · 剩余 %d 盏" % (self._lightsout_moves, len(self._lightsout_cells))
        self._set_frame({game_mod.GRID_KEYS[i]: game_mod.COLOR_WARM for i in self._lightsout_cells})
        self._update_ui()

    # ---------- 极速十连 ----------
    def _start_race(self):
        self._race_round = 0
        self._race_total_ms = 0
        self._race_key = None
        self._race_start = 0.0
        self._race_deadline = 0.0
        self._message = "极速十连开始！"
        self._race_next()

    def _race_next(self):
        now = time.monotonic()
        if self._race_round >= 10:
            self._score = self._race_total_ms
            self._game_over("总用时 %d ms" % self._race_total_ms)
            return
        choices = [k for k in game_mod.RACE_KEYS if k != self._race_key]
        self._race_key = random.choice(choices)
        self._race_start = now
        self._race_deadline = now + 3.0
        self._level = self._race_round + 1
        self._state = "playing"
        self._message = "第 %d/10 个 · 按！" % self._level
        self._set_frame({self._race_key: game_mod.COLOR_GREEN})
        self._update_ui()

    def _race_press(self, code: str):
        if self._state != "playing":
            return
        now = time.monotonic()
        if code == self._race_key:
            elapsed = max(1, int((now - self._race_start) * 1000))
            self._race_total_ms += elapsed
            self._race_round += 1
            self._score = self._race_total_ms
            if self._race_round >= 10:
                self._game_over("总用时 %d ms" % self._race_total_ms)
            else:
                self._race_next()
        else:
            self._game_over("按错了！完成 %d 个" % self._race_round)

    # ---------- 定时器 ----------
    def _on_tick(self):
        if not self._running:
            return
        now = time.monotonic()
        if self._game == "whack":
            if self._state == "flash":
                if now >= self._flash_until:
                    if self._flash_next == "spawn":
                        self._spawn_mole()
            elif self._state == "playing":
                if now >= self._deadline:
                    self._whack_miss()
        elif self._game == "simon":
            if self._state == "showing":
                if now >= self._seq_next_time:
                    if self._seq_show_index < len(self._seq):
                        pad = self._seq[self._seq_show_index]
                        frame = self._simon_dim_frame()
                        frame[game_mod.SIMON_KEYS[pad]] = game_mod.SIMON_COLORS[pad]
                        self._set_frame(frame)
                        self._seq_show_index += 1
                        self._seq_next_time = now + 0.42
                    else:
                        self._state = "input"
                        self._seq_input_index = 0
                        self._input_flash_until = 0.0
                        self._set_frame(self._simon_dim_frame())
                        self._message = "轮到你了 (0/%d)" % len(self._seq)
                        self._update_ui()
            elif self._state == "input":
                if self._input_flash_until and now >= self._input_flash_until:
                    self._input_flash_until = 0.0
                    self._set_frame(self._simon_dim_frame())
            elif self._state == "flash":
                if now >= self._flash_until:
                    if self._flash_next == "simon_next":
                        self._seq.append(random.randrange(4))
                        self._level = len(self._seq)
                        self._start_simon_show()
        elif self._game == "reaction":
            if self._state == "waiting":
                if now >= self._wait_until:
                    self._state = "go"
                    self._reaction_key = random.choice(game_mod.REACTION_KEYS)
                    self._reaction_start = now
                    self._message = "按！"
                    self._set_frame({self._reaction_key: game_mod.COLOR_GREEN})
                    self._update_ui()
            elif self._state == "go":
                if now - self._reaction_start > 3.0:
                    self._game_over("超时了！")
        elif self._game == "combo":
            if now >= self._combo_end:
                self._game_over("时间到 · 得分 %d" % self._score)
            elif self._state == "flash":
                if now >= self._combo_next_time:
                    self._spawn_combo()
        elif self._game == "rhythm":
            if self._state == "waiting":
                if now >= self._rhythm_next_beat:
                    self._rhythm_next()
            elif self._state == "beat":
                if now - self._rhythm_beat_time > 0.28:
                    self._rhythm_miss("错过！")
            elif self._state == "hit":
                if now >= self._rhythm_next_beat:
                    self._rhythm_beat_index += 1
                    self._rhythm_next()
        elif self._game == "memory":
            if self._memory_phase == "showing":
                if now >= self._memory_show_until:
                    self._memory_phase = "input"
                    self._state = "input"
                    self._memory_deadline = now + max(2.5, 1.0 + len(self._memory_pattern) * 0.8)
                    self._set_frame({})
                    self._message = "按下刚才亮起的 %d 个键" % len(self._memory_pattern)
                    self._update_ui()
            elif self._memory_phase == "input":
                if now >= self._memory_deadline:
                    self._game_over("超时了！记住 %d 个" % self._score)
            elif self._memory_phase == "flash":
                if now >= self._memory_next_time:
                    self._level = min(9, self._level + 1)
                    self._memory_pattern = random.sample(game_mod.GRID_KEYS, self._level)
                    self._memory_input = set()
                    self._memory_phase = "showing"
                    self._memory_show_until = now + 1.3
                    self._state = "showing"
                    self._message = "记住亮起的键…"
                    self._set_frame({k: game_mod.COLOR_CYAN for k in self._memory_pattern})
                    self._update_ui()
        elif self._game == "count":
            if self._count_phase == "showing":
                if now >= self._count_show_until:
                    self._count_phase = "input"
                    self._state = "input"
                    self._count_deadline = now + 3.0
                    self._set_frame({})
                    self._message = "按 1–9 回答亮灯数量"
                    self._update_ui()
            elif self._count_phase == "input":
                if now >= self._count_deadline:
                    self._count_wrong("超时了！")
            elif self._count_phase == "flash":
                if now >= self._count_next_time:
                    self._count_round += 1
                    self._start_count_round()
        elif self._game == "odd":
            if self._state == "playing":
                if now >= self._odd_deadline:
                    self._odd_miss("超时了！")
            elif self._state == "flash":
                if now >= self._odd_next_time:
                    self._start_odd_round()
        elif self._game == "multi":
            if now >= self._multi_end:
                self._game_over("时间到 · 完成 %d 组" % self._score)
            elif self._state == "flash":
                if now >= self._multi_next_time:
                    self._spawn_multi()
        elif self._game == "lightsout":
            if now >= self._lightsout_deadline:
                self._game_over("超时了！剩余 %d 盏" % len(self._lightsout_cells))
        elif self._game == "race":
            if self._state == "playing" and now >= self._race_deadline:
                self._game_over("超时了！完成 %d 个" % self._race_round)

    # ---------- 输入 ----------
    def handle_key(self, code: str, pressed: bool, repeat: bool = False):
        if not self.isVisible():
            return
        self.keyboard.flash_key(code)
        if pressed:
            if repeat or code in self._held:
                return
            self._held.add(code)
        else:
            self._held.discard(code)
            return
        if not self._running:
            return
        if self._game == "whack":
            if self._state == "playing" and code == self._mole:
                self._whack_hit()
        elif self._game == "simon":
            if self._state == "input" and code in game_mod.SIMON_KEYS:
                self._simon_press(game_mod.SIMON_KEYS.index(code))
        elif self._game == "reaction":
            self._reaction_press(code)
        elif self._game == "combo":
            self._combo_press(code)
        elif self._game == "rhythm":
            self._rhythm_press(code)
        elif self._game == "memory":
            self._memory_press(code)
        elif self._game == "count":
            self._count_press(code)
        elif self._game == "odd":
            self._odd_press(code)
        elif self._game == "multi":
            self._multi_press(code)
        elif self._game == "lightsout":
            self._lightsout_press(code)
        elif self._game == "race":
            self._race_press(code)

    def handle_matrix_key(self, index: int, pressed: int):
        code = MATRIX_TO_CODE.get(index)
        if code:
            self.handle_key(code, bool(pressed))

    # ---------- 生命周期 ----------
    def set_link(self, link):
        self._link = link

    def on_leave(self):
        if self._running:
            self._stop_game()
        else:
            self._restore_leds()

    def reload_data(self):
        self._scores = game_mod.ScoreStore()
        self._update_ui()

    def shutdown(self):
        self._tick_timer.stop()
        self._restore_leds()
