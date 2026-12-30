# -*- coding: utf-8 -*-
"""可点击/键盘演奏的迷你钢琴键盘(参照 autopiano.cn 的按键映射)。"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from .. import theme
from ..core import midi as midi_mod
from .common import font, rounded_path

# 1.5 个八度:C .. F' (白键 11 个,黑键 7 个),映射与 autopiano.cn 习惯一致
WHITE = [
    ("KeyA", "A", 0), ("KeyS", "S", 2), ("KeyD", "D", 4), ("KeyF", "F", 5),
    ("KeyG", "G", 7), ("KeyH", "H", 9), ("KeyJ", "J", 11), ("KeyK", "K", 12),
    ("KeyL", "L", 14), ("Semicolon", ";", 16), ("Quote", "'", 17),
]
BLACK = [
    ("KeyW", "W", 1, 0), ("KeyE", "E", 3, 1), ("KeyT", "T", 6, 3),
    ("KeyY", "Y", 8, 4), ("KeyU", "U", 10, 5), ("KeyO", "O", 13, 7),
    ("KeyP", "P", 15, 8),
]
CODE_TO_OFFSET = {code: off for code, _hint, off in WHITE}
CODE_TO_OFFSET.update({code: off for code, _hint, off, _after in BLACK})


class PianoWidget(QWidget):
    note_on = Signal(int)
    note_off = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._base = 60
        self._active = set()
        self._mouse_note = None
        self.setFixedHeight(118)
        self.setMinimumWidth(420)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)

    # ---------- 音高 ----------
    def set_base(self, root_pc: int, octave: int):
        base = 12 * (int(octave) + 1) + int(root_pc) % 12
        if base != self._base:
            self.release_all()
            self._base = base
            self.update()

    def code_to_note(self, code: str):
        off = CODE_TO_OFFSET.get(code)
        return None if off is None else self._base + off

    def note_for_code(self, code: str):
        return self.code_to_note(code)

    # ---------- 播放状态 ----------
    def press_note(self, note: int):
        if note in self._active:
            return
        self._active.add(note)
        self.update()
        self.note_on.emit(note)

    def release_note(self, note: int):
        if note not in self._active:
            return
        self._active.discard(note)
        self.update()
        self.note_off.emit(note)

    def release_all(self):
        notes = list(self._active)
        self._active.clear()
        self._mouse_note = None
        self.update()
        for note in notes:
            self.note_off.emit(note)

    # ---------- 几何 ----------
    def _white_rect(self, i: int) -> QRectF:
        w = self.width() / float(len(WHITE))
        return QRectF(i * w + 1, 1, w - 2, self.height() - 2)

    def _black_rect(self, after_white: int) -> QRectF:
        ww = self.width() / float(len(WHITE))
        bw = ww * 0.60
        x = (after_white + 1) * ww - bw / 2.0
        return QRectF(x, 1, bw, (self.height() - 2) * 0.62)

    def _hit_note(self, pos: QPointF):
        for code, _hint, off, after in BLACK:
            if self._black_rect(after).contains(pos):
                return self._base + off
        for i, (_code, _hint, off) in enumerate(WHITE):
            if self._white_rect(i).contains(pos):
                return self._base + off
        return None

    # ---------- 鼠标 ----------
    def _set_mouse_note(self, note):
        if note == self._mouse_note:
            return
        if self._mouse_note is not None:
            self.release_note(self._mouse_note)
        self._mouse_note = note
        if note is not None:
            self.press_note(note)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._set_mouse_note(self._hit_note(event.position()))
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            hit = self._hit_note(event.position())
            # 只在同一按键区域移动时切换(按下跨键滑奏)
            if hit is not None and hit != self._mouse_note:
                self._set_mouse_note(hit)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._set_mouse_note(None)
            return
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event):
        if self._mouse_note is not None:
            self._set_mouse_note(None)
        super().leaveEvent(event)

    # ---------- 绘制 ----------
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        # 白键
        for i, (_code, hint, off) in enumerate(WHITE):
            note = self._base + off
            r = self._white_rect(i)
            path = rounded_path(r, 6)
            on = note in self._active
            g = QLinearGradient(0, r.top(), 0, r.bottom())
            if theme.is_light():
                g.setColorAt(0.0, QColor("#ffffff"))
                g.setColorAt(1.0, QColor("#e9edf2"))
                border = QColor(15, 23, 42, 36)
            else:
                g.setColorAt(0.0, QColor(250, 252, 255, 242))
                g.setColorAt(1.0, QColor(214, 224, 235, 230))
                border = QColor(0, 0, 0, 80)
            if on:
                g.setColorAt(0.0, QColor("#8ef0f4"))
                g.setColorAt(1.0, QColor(theme.ACCENT))
            p.setPen(QPen(border, 1))
            p.setBrush(g)
            p.drawPath(path)

            p.setFont(font(8.5, QFont.Weight.Medium, mono=True))
            p.setPen(QColor(20, 28, 38, 170))
            name = midi_mod.midi_note_name(note)
            p.drawText(QRectF(r.left(), r.top() + 6, r.width(), 14),
                       Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, name)
            p.setFont(font(10, QFont.Weight.DemiBold, mono=True))
            p.setPen(QColor(20, 28, 38, 190))
            p.drawText(QRectF(r.left(), r.bottom() - 24, r.width(), 18),
                       Qt.AlignmentFlag.AlignCenter, hint)

        # 黑键
        for _code, hint, off, after in BLACK:
            note = self._base + off
            r = self._black_rect(after)
            path = rounded_path(r, 5)
            on = note in self._active
            g = QLinearGradient(0, r.top(), 0, r.bottom())
            if on:
                g.setColorAt(0.0, QColor("#ffb38a"))
                g.setColorAt(1.0, QColor(theme.WARM))
            else:
                g.setColorAt(0.0, QColor(58, 66, 78))
                g.setColorAt(1.0, QColor(16, 20, 26))
            p.setPen(QPen(QColor(0, 0, 0, 140), 1))
            p.setBrush(g)
            p.drawPath(path)
            p.setFont(font(9, QFont.Weight.DemiBold, mono=True))
            p.setPen(QColor(235, 242, 250, 215) if not on else QColor("#2a0f06"))
            p.drawText(QRectF(r.left(), r.bottom() - 18, r.width(), 14),
                       Qt.AlignmentFlag.AlignCenter, hint)
