# -*- coding: utf-8 -*-
"""公共绘制工具与基础控件:颜色解析、字体、卡片、分段控件、芯片标签。"""
from __future__ import annotations

import re
import weakref

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QLabel, QPushButton, QSizePolicy, QWidget

from .. import theme


# ---------- 主题刷新注册(标签颜色 / 控件局部样式)----------
_THEMED_LABELS = []
_RESTYLERS = []


def _refresh_labels():
    alive = []
    for ref in _THEMED_LABELS:
        lbl = ref()
        if lbl is None:
            continue
        try:
            token = lbl.property("m60_token")
            color = getattr(theme, token) if token else lbl.property("m60_base_color")
            lbl.setStyleSheet("QLabel { color: %s; background: transparent; }" % color)
            alive.append(ref)
        except RuntimeError:
            pass
    _THEMED_LABELS[:] = alive


def _apply_restylers():
    alive = []
    for ref, fn in _RESTYLERS:
        widget = ref()
        if widget is None:
            continue
        try:
            fn(widget)
            alive.append((ref, fn))
        except RuntimeError:
            pass
    _RESTYLERS[:] = alive


def register_restyler(widget, fn):
    """注册局部样式刷新函数(主题切换时调用 fn(widget))。"""
    _RESTYLERS.append((weakref.ref(widget), fn))


theme.subscribe(_refresh_labels)
theme.subscribe(_apply_restylers)


def qcolor(spec, alpha=None) -> QColor:
    """解析 '#rrggbb' / 'rgba(r,g,b,a)' / (r,g,b[,a]) / QColor 为 QColor。"""
    if isinstance(spec, QColor):
        c = QColor(spec)
    elif isinstance(spec, (tuple, list)):
        r, g, b = spec[:3]
        a = spec[3] if len(spec) > 3 else 255
        c = QColor(int(r), int(g), int(b), int(a))
    elif isinstance(spec, str):
        s = spec.strip()
        m = re.match(r"rgba?\(([^)]+)\)", s)
        if m:
            parts = [float(x) for x in m.group(1).split(",")]
            r, g, b = (int(round(x)) for x in parts[:3])
            a = int(round(parts[3] * 255)) if len(parts) > 3 else 255
            c = QColor(r, g, b, a)
        else:
            c = QColor(s)
    else:
        c = QColor(spec)
    if alpha is not None:
        c.setAlpha(int(round(alpha * 255)) if isinstance(alpha, float) and alpha <= 1 else int(alpha))
    return c


def font(px: float, weight=QFont.Weight.Normal, spacing: float = 0.0, mono: bool = False) -> QFont:
    f = QFont()
    f.setFamilies(theme.MONO_FAMILIES if mono else theme.FONT_FAMILIES)
    f.setPixelSize(max(1, int(round(px))))
    f.setWeight(weight)
    if spacing:
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    return f


def make_label(text: str, px: float, weight=QFont.Weight.Normal, color: str = None,
               spacing: float = 0.0, mono: bool = False) -> QLabel:
    if color is None:
        color = theme.TEXT
    lbl = QLabel(text)
    lbl.setFont(font(px, weight, spacing, mono))
    lbl.setProperty("m60_token", theme.token_of(color))
    lbl.setProperty("m60_base_color", color if isinstance(color, str) else "")
    lbl.setStyleSheet("QLabel { color: %s; background: transparent; }" % color)
    _THEMED_LABELS.append(weakref.ref(lbl))
    return lbl


def rounded_path(rect: QRectF, radius: float) -> QPainterPath:
    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    return path


class Card(QWidget):
    """样张 .card:圆角 18px、白 4.5%→1.6% 渐变底、白 7.5% 描边(亮色为白卡 + 淡描边)。"""

    def __init__(self, parent=None, radius: float = theme.RADIUS):
        super().__init__(parent)
        self._radius = radius
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        register_restyler(self, lambda w: w.update())

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = rounded_path(r, self._radius)
        g = QLinearGradient(0, 0, 0, self.height())
        if theme.is_light():
            g.setColorAt(0.0, QColor(255, 255, 255, 242))
            g.setColorAt(1.0, QColor(255, 255, 255, 204))
            border = QColor(15, 23, 42, 26)
        else:
            g.setColorAt(0.0, QColor(255, 255, 255, 12))
            g.setColorAt(1.0, QColor(255, 255, 255, 4))
            border = QColor(255, 255, 255, 19)
        p.fillPath(path, QBrush(g))
        p.setPen(QPen(border, 1))
        p.drawPath(path)


class Chip(QLabel):
    """样张 .chip:圆角胶囊,可含 LED 圆点与加粗值。"""

    def __init__(self, html: str, parent=None):
        super().__init__("", parent)
        self._raw_html = html
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setFont(font(11.5))
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

        def restyle(w):
            super(Chip, w).setText(theme.themed_html(w._raw_html))
            w.setStyleSheet(
                "QLabel { color:%s; padding:7px 11px; border-radius:20px;"
                " border:1px solid %s; background:%s; }"
                % (theme.SECONDARY, theme.LINE, theme.PANEL)
            )

        restyle(self)
        register_restyler(self, restyle)

    def setText(self, text: str):
        self._raw_html = text
        super().setText(theme.themed_html(text))


class SegmentedControl(QWidget):
    """样张 .seg:分段切换按钮。"""

    changed = Signal(str)

    def __init__(self, options, current=None, parent=None, compact: bool = False):
        super().__init__(parent)
        self._options = list(options)
        self._current = current if current is not None else self._options[0][0]
        self._compact = compact
        self._hover = -1
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setFont(font(11.5))
        register_restyler(self, lambda w: w.update())

    def current(self) -> str:
        return self._current

    def set_current(self, key: str):
        if key != self._current:
            self._current = key
            self.update()

    def sizeHint(self) -> QSize:
        fm = self.fontMetrics()
        pad = 15 if self._compact else 24
        w = 6
        for _, label in self._options:
            w += fm.horizontalAdvance(label) + pad + 2
        return QSize(w, 28 if self._compact else 30)

    def _button_rects(self):
        fm = self.fontMetrics()
        pad = 15 if self._compact else 24
        rects = []
        x = 3.0
        for key, label in self._options:
            w = fm.horizontalAdvance(label) + pad
            rects.append((key, QRectF(x, 3, w, self.height() - 6)))
            x += w + 2
        return rects

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        outer = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(qcolor(theme.LINE), 1))
        p.setBrush(theme.well(77))
        p.drawRoundedRect(outer, 10, 10)
        p.setFont(self.font())
        for key, r in self._button_rects():
            on = key == self._current
            if on:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(theme.accent_alpha(41))
                p.drawRoundedRect(r, 7, 7)
                p.setPen(QColor(theme.ACCENT))
            else:
                p.setPen(QColor(theme.SECONDARY))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, dict(self._options)[key])

    def mousePressEvent(self, event):
        for key, r in self._button_rects():
            if r.contains(event.position()):
                if key != self._current:
                    self._current = key
                    self.update()
                    self.changed.emit(key)
                return
        super().mousePressEvent(event)


class TinyButton(QPushButton):
    """样张 .tiny-btn:青色描边小按钮。"""

    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFont(font(11))

        def restyle(w):
            w.setStyleSheet(
                "QPushButton { color:%s; background:rgba(92,225,230,.10);"
                " border:1px solid rgba(92,225,230,.28); padding:6px 11px; border-radius:8px; }"
                "QPushButton:hover { background:rgba(92,225,230,.18); }"
                "QPushButton:pressed { background:rgba(92,225,230,.26); }" % theme.ACCENT
            )

        restyle(self)
        register_restyler(self, restyle)


class LinkLabel(QLabel):
    """样张 .link:弱化文字链接。"""

    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setFont(font(11))
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        def restyle(w):
            w.setStyleSheet("QLabel { color:%s; }" % theme.MUTED)

        restyle(self)
        register_restyler(self, restyle)


class Avatar(QWidget):
    """样张 .avatar:橙色渐变圆形头像。"""

    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        self._text = text
        self.setFixedSize(32, 32)
        register_restyler(self, lambda w: w.update())

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(1, 1, 30, 30)
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0.0, QColor("#ff9d6c"))
        g.setColorAt(0.55, QColor("#ff6b45"))
        g.setColorAt(1.0, QColor("#c2410c"))
        p.setPen(QPen(theme.soft(46), 2))
        p.setBrush(QBrush(g))
        p.drawEllipse(r)
        p.setFont(font(12, QFont.Weight.Bold))
        p.setPen(QColor("#2a0f06"))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, self._text)


class VLine(QWidget):
    """1px 竖分隔线。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(1)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        register_restyler(self, lambda w: w.update())

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), theme.soft(19))


def _apply_theme_style(widget, builder):
    builder(widget)
    register_restyler(widget, builder)


def style_accent_button(button, padding="8px 16px"):
    """主操作按钮(主色实心底)。"""
    def build(w):
        w.setStyleSheet(
            f"QPushButton {{ color:{theme.ON_ACCENT}; background:{theme.ACCENT};"
            f" border:0; padding:{padding}; border-radius:9px; font-weight:600; }}"
            f"QPushButton:hover {{ background:{theme.ACCENT_HOVER}; }}"
            f"QPushButton:pressed {{ background:{theme.ACCENT_PRESSED}; }}"
        )

    _apply_theme_style(button, build)


def style_soft_accent_button(button):
    """主色描边按钮 / 可勾选切换钮。"""
    def build(w):
        w.setStyleSheet(
            f"QPushButton {{ color:{theme.ACCENT}; background:rgba(92,225,230,.10);"
            " border:1px solid rgba(92,225,230,.28); padding:6px 12px; border-radius:8px; }"
            "QPushButton:hover { background:rgba(92,225,230,.18); }"
            f"QPushButton:checked {{ color:{theme.ON_ACCENT}; background:{theme.ACCENT};"
            f" border-color:{theme.ACCENT}; font-weight:600; }}"
        )

    _apply_theme_style(button, build)


def style_combo(combo):
    """主题感知下拉框。"""
    def build(w):
        border = "rgba(15,23,42,.18)" if theme.is_light() else "rgba(255,255,255,.12)"
        w.setStyleSheet(
            f"QComboBox {{ color:{theme.TEXT}; background:{theme.BASE_BG};"
            f" border:1px solid {border}; border-radius:8px; padding:5px 10px; }}"
            "QComboBox::drop-down { border:0; width:18px; }"
            f"QComboBox QAbstractItemView {{ background:{theme.MENU_BG}; color:{theme.TEXT};"
            f" border:1px solid {border};"
            " selection-background-color:rgba(92,225,230,.25); }"
        )

    _apply_theme_style(combo, build)


def style_checkbox(cb):
    """主题感知复选框。"""
    def build(w):
        border = "rgba(15,23,42,.24)" if theme.is_light() else "rgba(255,255,255,.18)"
        bg = "#ffffff" if theme.is_light() else "rgba(255,255,255,.04)"
        w.setStyleSheet(
            f"QCheckBox {{ color:{theme.SECONDARY}; spacing:8px; }}"
            "QCheckBox::indicator { width:16px; height:16px; border-radius:5px;"
            f" border:1px solid {border}; background:{bg}; }}"
            f"QCheckBox::indicator:checked {{ background:{theme.ACCENT};"
            f" border-color:{theme.ACCENT}; }}"
        )

    _apply_theme_style(cb, build)


def style_scroll(scroll):
    """主题感知竖向滚动区(细滚动条)。"""
    def build(w):
        handle = "rgba(15,23,42,.24)" if theme.is_light() else "rgba(255,255,255,.28)"
        w.setStyleSheet(
            "QScrollArea { background: transparent; border: 0; }"
            "QScrollBar:vertical { background: transparent; width: 6px; margin: 0; }"
            f"QScrollBar::handle:vertical {{ background: {handle}; border-radius: 3px; min-height: 24px; }}"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }"
        )

    _apply_theme_style(scroll, build)


def style_dialog(dialog):
    """主题感知弹窗(自定义时间段)。"""
    def build(w):
        border = "rgba(15,23,42,.18)" if theme.is_light() else "rgba(255,255,255,.12)"
        w.setStyleSheet(
            f"QDialog {{ background:{theme.DIALOG_BG}; }}"
            f"QLabel {{ color:{theme.SECONDARY}; font-size:12px; }}"
            f"QDateEdit {{ background:{theme.BASE_BG}; color:{theme.TEXT};"
            f" border:1px solid {border}; border-radius:8px; padding:6px 10px; min-width:130px; }}"
            "QDateEdit::drop-down { border:0; width:18px; }"
            f"QPushButton {{ color:{theme.ACCENT}; background:rgba(92,225,230,.10);"
            " border:1px solid rgba(92,225,230,.28); padding:6px 14px; border-radius:8px; }"
            "QPushButton:hover { background:rgba(92,225,230,.18); }"
        )

    _apply_theme_style(dialog, build)
