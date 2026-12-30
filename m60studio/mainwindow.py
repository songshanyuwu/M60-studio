# -*- coding: utf-8 -*-
"""主窗口:背景氛围光 + 侧边栏导航 + 页面堆栈 + 全局按键转发。"""
from __future__ import annotations

import math

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetricsF,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractSpinBox,
    QApplication,
    QHBoxLayout,
    QLineEdit,
    QMainWindow,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import theme
from .core import device as device_mod
from .core.keymap import qt_key_to_code
from .core.link import DeviceLink
from .core.settings import SettingsStore
from .pages.diagnostics_page import DiagnosticsPage
from .pages.games_page import GamesPage
from .pages.light_page import LightPage
from .pages.midi_page import MidiPage
from .pages.numpad_page import NumpadPage
from .pages.overview_page import OverviewPage
from .pages.pomodoro_page import PomodoroPage
from .pages.prefs_page import PrefsPage
from .pages.stats_page import StatsPage
from .pages.transfer_page import TransferPage
from .widgets.common import font, make_label, register_restyler, rounded_path
from .widgets.icons import draw_icon

NAV_GROUPS = [
    ("设备", [
        ("overview", "布局总览", "layout", ""),
        ("stats", "打字统计", "stats", ""),
        ("diagnostics", "键盘诊断", "shield", ""),
    ]),
    ("玩法", [
        ("light", "灯光与音乐", "music", ""),
        ("midi", "MIDI 和弦", "midi", ""),
        ("pomodoro", "番茄钟", "pomodoro", ""),
        ("games", "LED 游戏", "games", "11"),
        ("numpad", "数字小键盘层", "numpad", ""),
    ]),
    ("配置", [
        ("transfer", "导入导出", "import", ""),
        ("prefs", "偏好设置", "settings", ""),
    ]),
]


class Backdrop(QWidget):
    """样张 .window + body::before:暗色渐变底 + 三处氛围光。"""

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        g = QLinearGradient(0, 0, 0, h)
        g.setColorAt(0.0, QColor(theme.WIN_BG_TOP))
        g.setColorAt(1.0, QColor(theme.WIN_BG_BOTTOM))
        p.fillRect(self.rect(), QBrush(g))
        for cx, cy, radius, color, alpha in theme.AMBIENT:
            c = QPointF(cx / 100.0 * w, cy / 100.0 * h)
            rg = QRadialGradient(c, radius * 1.35)
            col = QColor(color)
            col.setAlphaF(alpha)
            rg.setColorAt(0.0, col)
            col2 = QColor(color)
            col2.setAlphaF(0.0)
            rg.setColorAt(0.6, col2)
            p.fillRect(self.rect(), QBrush(rg))


class NavItem(QAbstractButton):
    def __init__(self, key: str, label: str, icon: str, badge: str = "", parent=None):
        super().__init__(parent)
        self.key = key
        self._label = label
        self._icon = icon
        self._badge = badge
        self.setCheckable(True)
        self.setAutoExclusive(True)
        self.setFixedHeight(36)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        register_restyler(self, lambda w: w.update())

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        active = self.isChecked()
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if active:
            g = QLinearGradient(0, 0, w, 0)
            g.setColorAt(0.0, theme.accent_alpha(41))
            g.setColorAt(1.0, theme.accent_alpha(10))
            p.setPen(QPen(theme.accent_alpha(56), 1))
            p.setBrush(QBrush(g))
            p.drawRoundedRect(r, 10, 10)
            # 左侧亮条 + 发光
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(theme.accent_alpha(60))
            p.drawRoundedRect(QRectF(-2.5, 8, 8, h - 16), 4, 4)
            p.setBrush(QColor(theme.ACCENT))
            p.drawRoundedRect(QRectF(0, 8, 3, h - 16), 1.5, 1.5)
        icon_color = QColor(theme.STRONG) if active else QColor(theme.SECONDARY)
        draw_icon(p, self._icon, QRectF(10, (h - 16) / 2.0, 16, 16), icon_color, 1.7)
        p.setFont(font(13, QFont.Weight.DemiBold if active else QFont.Weight.Normal, spacing=0.1))
        p.setPen(QColor(theme.STRONG) if active else QColor(theme.SECONDARY))
        fm = QFontMetricsF(p.font())
        p.drawText(QPointF(36, (h - fm.height()) / 2.0 + fm.ascent()), self._label)
        if self._badge:
            bf = font(10, QFont.Weight.Medium)
            bfm = QFontMetricsF(bf)
            bw = bfm.horizontalAdvance(self._badge) + 12
            bh = bfm.height() - 1
            pill = QRectF(w - 10 - bw, (h - bh) / 2.0, bw, bh)
            p.setPen(QPen(QColor(255, 107, 69, 77), 1))
            p.setBrush(QColor(255, 107, 69, 41))
            p.drawRoundedRect(pill, bh / 2.0, bh / 2.0)
            p.setFont(bf)
            p.setPen(QColor(theme.WARM_TEXT))
            p.drawText(pill, Qt.AlignmentFlag.AlignCenter, self._badge)


class Brand(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(58)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        logo = QRectF(8, 2, 36, 36)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.accent_alpha(45))
        p.drawRoundedRect(logo.adjusted(-3, 2, 3, 6), 14, 14)
        g = QLinearGradient(logo.topLeft(), logo.bottomRight())
        g.setColorAt(0.0, QColor("#5ce1e6"))
        g.setColorAt(0.45, QColor("#7dd3fc"))
        g.setColorAt(1.0, QColor("#a78bfa"))
        p.setBrush(QBrush(g))
        p.drawRoundedRect(logo, 11, 11)
        p.setFont(font(15, QFont.Weight.ExtraBold, spacing=-0.5))
        p.setPen(QColor("#061014"))
        p.drawText(logo, Qt.AlignmentFlag.AlignCenter, "M")
        p.setFont(font(14, QFont.Weight.DemiBold, spacing=0.2))
        p.setPen(QColor(theme.TEXT))
        p.drawText(QPointF(55, 2 + 15), "M60 Studio")
        p.setFont(font(10.5, QFont.Weight.Normal, spacing=0.8))
        p.setPen(QColor(theme.MUTED))
        p.drawText(QPointF(55, 2 + 15 + 14), "KEYBOARD COMPANION")


class DevicePill(QWidget):
    def __init__(self, info: device_mod.DeviceInfo, parent=None):
        super().__init__(parent)
        self._info = info
        self._phase = 0.0
        self.setFixedHeight(94)
        self._timer = QTimer(self)
        self._timer.setInterval(60)
        self._timer.timeout.connect(self._tick)
        register_restyler(self, lambda w: w.update())

    def _tick(self):
        self._phase += 0.12
        self.update()

    def set_info(self, info: device_mod.DeviceInfo):
        self._info = info
        self.update()

    def showEvent(self, event):
        self._timer.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        g = QLinearGradient(0, 0, 0, h)
        if theme.is_light():
            g.setColorAt(0.0, QColor(255, 255, 255, 242))
            g.setColorAt(1.0, QColor(255, 255, 255, 204))
            card_border = QColor(15, 23, 42, 26)
        else:
            g.setColorAt(0.0, QColor(255, 255, 255, 11))
            g.setColorAt(1.0, QColor(255, 255, 255, 4))
            card_border = QColor(255, 255, 255, 19)
        p.setPen(QPen(card_border, 1))
        p.setBrush(QBrush(g))
        p.drawRoundedRect(r, 14, 14)

        info = self._info
        dot = QPointF(16, 18)
        if info.connected:
            pulse = 0.5 + 0.5 * math.sin(self._phase)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(52, 211, 153, int(60 + 30 * pulse)))
            p.drawEllipse(dot, 6.5 + pulse, 6.5 + pulse)
            p.setBrush(QColor(theme.GREEN))
        else:
            p.setBrush(QColor(theme.DIM))
        p.drawEllipse(dot, 4, 4)

        p.setFont(font(12.5, QFont.Weight.DemiBold))
        p.setPen(QColor(theme.TEXT))
        p.drawText(QPointF(28, 22), "M60 已连接" if info.connected else "M60 未连接")

        p.setFont(font(11))
        p.setPen(QColor(theme.MUTED))
        if info.connected:
            fw = ("固件 " + info.firmware) if info.firmware else "固件版本未知"
            lines = ["%s · %s" % (info.transport or "USB-C", fw), "采样率 1000Hz · 延迟 1.2ms"]
        else:
            lines = ["请通过 USB-C 连接键盘", "挂载 CIRCUITPY 后自动识别"]
        for i, line in enumerate(lines):
            p.drawText(QPointF(12, 44 + i * 16), line)

        bar = QRectF(12, h - 16, w - 24, 4)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.soft(20))
        p.drawRoundedRect(bar, 2, 2)
        if info.connected:
            fill = QRectF(bar.x(), bar.y(), bar.width() * 0.86, bar.height())
            fg = QLinearGradient(fill.left(), 0, fill.right(), 0)
            fg.setColorAt(0.0, QColor(theme.GREEN))
            fg.setColorAt(1.0, QColor(theme.ACCENT))
            p.setBrush(QBrush(fg))
            p.drawRoundedRect(fill, 2, 2)


class Sidebar(QWidget):
    nav_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(214)
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 20, 14, 16)
        root.setSpacing(0)
        root.addWidget(Brand())
        root.addSpacing(8)
        self._items = {}
        for group, entries in NAV_GROUPS:
            lbl = make_label(group, 10.5, QFont.Weight.DemiBold, theme.DIM, spacing=1.2)
            lbl.setContentsMargins(10, 14, 10, 6)
            root.addWidget(lbl)
            for key, label, icon, badge in entries:
                item = NavItem(key, label, icon, badge)
                item.clicked.connect(lambda checked=False, k=key: self.nav_changed.emit(k))
                self._items[key] = item
                root.addWidget(item)
        root.addStretch(1)
        self._pill = DevicePill(device_mod.detect())
        root.addWidget(self._pill)

    def set_current(self, key: str):
        item = self._items.get(key)
        if item is not None and not item.isChecked():
            item.setChecked(True)

    def set_device(self, info: device_mod.DeviceInfo):
        self._pill.set_info(info)

    def paintEvent(self, event):
        p = QPainter(self)
        if theme.is_light():
            p.fillRect(self.rect(), QColor(15, 23, 42, 10))
        else:
            p.fillRect(self.rect(), QColor(0, 0, 0, 56))
        p.fillRect(QRectF(self.width() - 1, 0, 1, self.height()), theme.soft(19))


class ThemeToggle(QAbstractButton):
    """右上角明暗主题开关:暗色 / 亮色。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(118, 30)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("切换 暗色 / 亮色 主题")
        self.setAccessibleName("切换明暗主题")
        register_restyler(self, lambda w: w.update())

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        outer = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if theme.is_light():
            p.setPen(QPen(QColor(15, 23, 42, 32), 1))
            p.setBrush(QColor(255, 255, 255, 235))
        else:
            p.setPen(QPen(theme.soft(26), 1))
            p.setBrush(QColor(255, 255, 255, 14))
        p.drawRoundedRect(outer, h / 2.0, h / 2.0)

        half = w / 2.0
        segments = [("dark", "暗色", QRectF(3, 3, half - 4, h - 6)),
                    ("light", "亮色", QRectF(half + 1, 3, half - 4, h - 6))]
        for key, label, rect in segments:
            active = (key == theme.MODE)
            if active:
                p.setPen(QPen(theme.accent_alpha(84), 1))
                p.setBrush(theme.accent_alpha(45))
                p.drawRoundedRect(rect, (h - 6) / 2.0, (h - 6) / 2.0)
            color = QColor(theme.ACCENT if active else theme.MUTED)
            cx = rect.left() + 13
            cy = rect.center().y()
            if key == "dark":
                self._draw_moon(p, QPointF(cx, cy), color)
            else:
                self._draw_sun(p, QPointF(cx, cy), color)
            p.setPen(color)
            p.setFont(font(11, QFont.Weight.DemiBold if active else QFont.Weight.Normal))
            p.drawText(QRectF(cx + 8, rect.top(), rect.width() - 20, rect.height()),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, label)

    @staticmethod
    def _draw_moon(p: QPainter, c: QPointF, color: QColor):
        path = QPainterPath()
        path.moveTo(c.x() + 2.5, c.y() - 5.5)
        path.cubicTo(c.x() - 3.5, c.y() - 4.8, c.x() - 4.2, c.y() + 4.2, c.x() + 2.6, c.y() + 5.4)
        path.cubicTo(c.x() - 0.8, c.y() + 2.2, c.x() - 0.6, c.y() - 2.4, c.x() + 2.5, c.y() - 5.5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawPath(path)

    @staticmethod
    def _draw_sun(p: QPainter, c: QPointF, color: QColor):
        p.setPen(QPen(color, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(c, 2.6, 2.6)
        import math as _m
        for i in range(8):
            ang = _m.pi * i / 4.0
            dx, dy = _m.cos(ang), _m.sin(ang)
            p.drawLine(QPointF(c.x() + dx * 4.6, c.y() + dy * 4.6),
                       QPointF(c.x() + dx * 6.3, c.y() + dy * 6.3))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("M60 Studio · 键盘控制台")
        self.resize(1360, 900)
        self.setMinimumSize(1180, 900)

        self.settings = SettingsStore()
        theme.set_mode(self.settings.get("theme", "dark"))

        backdrop = Backdrop()
        self.setCentralWidget(backdrop)
        root = QHBoxLayout(backdrop)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.sidebar = Sidebar()
        self.sidebar.nav_changed.connect(self.show_page)
        root.addWidget(self.sidebar)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)
        topbar = QWidget()
        topbar.setFixedHeight(38)
        tb = QHBoxLayout(topbar)
        tb.setContentsMargins(24, 8, 24, 0)
        tb.addStretch(1)
        self.theme_toggle = ThemeToggle()
        self.theme_toggle.clicked.connect(self._toggle_theme)
        tb.addWidget(self.theme_toggle)
        right_layout.addWidget(topbar)

        self.stack = QStackedWidget()
        right_layout.addWidget(self.stack, 1)
        root.addWidget(right, 1)

        self.link = DeviceLink(parent=self)
        self.stats_page = StatsPage()
        self.overview_page = OverviewPage()
        self.diagnostics_page = DiagnosticsPage()
        self.light_page = LightPage()
        self.midi_page = MidiPage()
        self.pomodoro_page = PomodoroPage()
        self.games_page = GamesPage()
        self.numpad_page = NumpadPage()
        self.transfer_page = TransferPage()
        self.prefs_page = PrefsPage()
        pages = {
            "overview": self.overview_page,
            "stats": self.stats_page,
            "diagnostics": self.diagnostics_page,
            "light": self.light_page,
            "midi": self.midi_page,
            "pomodoro": self.pomodoro_page,
            "games": self.games_page,
            "numpad": self.numpad_page,
            "transfer": self.transfer_page,
            "prefs": self.prefs_page,
        }
        self._page_keys = list(pages.keys())
        for key in self._page_keys:
            self.stack.addWidget(pages[key])
        self.stats_page.set_link(self.link)
        self.overview_page.set_link(self.link)
        self.diagnostics_page.set_link(self.link)
        self.light_page.set_link(self.link)
        self.midi_page.set_link(self.link)
        self.pomodoro_page.set_link(self.link)
        self.games_page.set_link(self.link)
        self.numpad_page.set_link(self.link)
        self.prefs_page.set_link(self.link)
        self.pomodoro_page.pomodoro_changed.connect(self.stats_page.reload)
        self.transfer_page.data_imported.connect(self._on_data_imported)
        self.prefs_page.settings_changed.connect(self._on_settings_changed)
        self.prefs_page.typing_sound_changed.connect(self._on_typing_sound_changed)
        self.prefs_page.reset_requested.connect(self._on_data_reset)
        self.link.key_event.connect(self._on_link_key)
        self.link.connected_changed.connect(self._on_link_connected)
        self._current_key = "stats"
        if self.settings.get("auto_connect", True):
            self.link.start()
        self._on_link_connected(self.link.is_connected())
        start_page = self.settings.get("start_page", "stats")
        if start_page not in self._page_keys:
            start_page = "stats"
        self.show_page(start_page)

        QApplication.instance().installEventFilter(self)

    def _toggle_theme(self):
        new_mode = "dark" if theme.is_light() else "light"
        theme.set_mode(new_mode)
        self.settings.set("theme", new_mode)
        for widget in self.findChildren(QWidget):
            try:
                widget.update()
            except TypeError:
                pass
        self.sidebar.update()

    def show_page(self, key: str):
        if key not in self._page_keys:
            return
        current = self.stack.currentWidget()
        if current is self.midi_page and key != "midi":
            self.midi_page.on_leave()
        if current is self.games_page and key != "games":
            self.games_page.on_leave()
        if current is self.pomodoro_page and key != "pomodoro":
            self.pomodoro_page.on_leave()
        if current is self.numpad_page and key != "numpad":
            self.numpad_page.on_leave()
        self._current_key = key
        self.stack.setCurrentWidget(self.stack.widget(self._page_keys.index(key)))
        self.sidebar.set_current(key)
        page = self.stack.currentWidget()
        if hasattr(page, "on_enter") and key in ("pomodoro", "numpad"):
            page.on_enter()
        if key == "stats":
            self.stats_page.reload()
        if key in ("light", "overview") and self.link.is_connected():
            self.link.request_state()

    def _on_link_connected(self, connected: bool):
        info = device_mod.detect()
        info.connected = connected
        self.sidebar.set_device(info)

    def _on_settings_changed(self):
        self.pomodoro_page.reload_data()

    def _on_typing_sound_changed(self, key: str):
        """偏好设置切换敲击音效后,立即应用到正在播放的打字音效并试听。"""
        self.stats_page.apply_typing_sound_setting(key=key, preview=True)

    def _on_data_imported(self):
        self.stats_page.reload()
        self.light_page.reload_data()
        self.pomodoro_page.reload_data()
        self.games_page.reload_data()
        self.numpad_page.reload_data()
        self.overview_page.reload_data()
        self.prefs_page.reload_data()
        self.transfer_page.reload_data()

    def _on_data_reset(self):
        self.stats_page.reload()
        self.light_page.reload_data()
        self.pomodoro_page.reload_data()
        self.games_page.reload_data()
        self.numpad_page.reload_data()
        self.overview_page.reload_data()
        self.prefs_page.reload_data()
        self.transfer_page.reload_data()

    def _on_link_key(self, index: int, pressed: int):
        current = self.stack.currentWidget()
        if current is self.midi_page:
            self.midi_page.handle_matrix_key(index, pressed)
        elif current is self.games_page:
            self.games_page.handle_matrix_key(index, pressed)
        elif current is self.numpad_page:
            self.numpad_page.handle_matrix_key(index, pressed)
        elif current is self.overview_page:
            self.overview_page.handle_matrix_key(index, pressed)
        elif current is self.diagnostics_page:
            self.diagnostics_page.handle_matrix_key(index, pressed)

    def changeEvent(self, event):
        if event.type() == QEvent.Type.ActivationChange:
            if hasattr(self, "light_page"):
                self.light_page.on_app_active(self.isActiveWindow())
        super().changeEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        if hasattr(self, "light_page") and self.isActiveWindow():
            self.light_page.on_app_active(True)

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease) and self.isActiveWindow():
            focus = QApplication.focusWidget()
            if not isinstance(focus, (QLineEdit, QAbstractSpinBox)):
                code = qt_key_to_code(event)
                if code:
                    current = self.stack.currentWidget()
                    is_press = event.type() == QEvent.Type.KeyPress
                    if current is self.stats_page and is_press:
                        self.stats_page.handle_key(code, repeat=event.isAutoRepeat())
                    elif current is self.midi_page:
                        self.midi_page.handle_key(code, is_press, repeat=event.isAutoRepeat())
                    elif current is self.games_page:
                        self.games_page.handle_key(code, is_press, repeat=event.isAutoRepeat())
                    elif current is self.numpad_page:
                        self.numpad_page.handle_key(code, is_press, repeat=event.isAutoRepeat())
                    elif current is self.overview_page:
                        self.overview_page.handle_key(code, is_press, repeat=event.isAutoRepeat())
        return super().eventFilter(obj, event)

    def closeEvent(self, event):
        self.stats_page.shutdown()
        self.diagnostics_page.shutdown()
        self.light_page.shutdown()
        self.midi_page.shutdown()
        self.pomodoro_page.shutdown()
        self.games_page.shutdown()
        self.numpad_page.shutdown()
        self.link.stop()
        QApplication.instance().removeEventFilter(self)
        super().closeEvent(event)
