# -*- coding: utf-8 -*-
"""QPainter 自绘键帽热力图组件 —— 样张 .key / .kb-stage.rgb 的 Qt 复刻。

支持:
  - 热力图模式:7 段热度色板叠层,透明度 = 0.08 + heat * 0.9
  - 背光预览模式:按行列渐变的彩虹色相 + 键帽外发光 + 背景氛围光
  - 按压态:下移 3px、提亮 1.3、青色外发光,150ms 复位
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QConicalGradient,
    QFont,
    QFontMetricsF,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

from .. import theme
from ..keyboard_layout import ALL_KEYS, DEMO_HEAT, KEYMAP
from .common import font, qcolor, rounded_path

PRESS_MS = 150


def _box_blur(img: QImage, radius: int) -> QImage:
    """对 ARGB32 图像做可分离盒式模糊(用于背景氛围光)。"""
    w, h = img.width(), img.height()
    src = [[img.pixel(x, y) for x in range(w)] for y in range(h)]
    tmp = [[0] * w for _ in range(h)]
    for y in range(h):
        row = src[y]
        for x in range(w):
            a = r = g = b = 0
            n = 0
            for k in range(max(0, x - radius), min(w, x + radius + 1)):
                px = row[k]
                a += (px >> 24) & 255
                r += (px >> 16) & 255
                g += (px >> 8) & 255
                b += px & 255
                n += 1
            tmp[y][x] = ((a // n) << 24) | ((r // n) << 16) | ((g // n) << 8) | (b // n)
    out = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(Qt.GlobalColor.transparent)
    for y in range(h):
        for x in range(w):
            a = r = g = b = 0
            n = 0
            for k in range(max(0, y - radius), min(h, y + radius + 1)):
                px = tmp[k][x]
                a += (px >> 24) & 255
                r += (px >> 16) & 255
                g += (px >> 8) & 255
                b += px & 255
                n += 1
            out.setPixel(x, y, ((a // n) << 24) | ((r // n) << 16) | ((g // n) << 8) | (b // n))
    return out


class KeyboardWidget(QWidget):
    key_pressed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._heat = dict(DEMO_HEAT)
        self._mode = "heat"
        self._pressed = set()
        self._timers = {}
        self._glow_opacity = 0.55
        self._glow_phase = 0.0
        self._glow_cache = None
        self._key_colors = None
        self._labels = None
        self._hide_secondary = False
        self._selection = set()
        self._selection_color = (92, 225, 230)
        self._dim_unselected = False
        self._glow_timer = QTimer(self)
        self._glow_timer.setInterval(50)
        self._glow_timer.timeout.connect(self._tick_glow)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    # ---------- 外部接口 ----------
    def mode(self) -> str:
        return self._mode

    def set_mode(self, mode: str):
        if mode not in ("heat", "rgb") or mode == self._mode:
            return
        self._mode = mode
        if mode == "rgb":
            self._glow_timer.start()
        else:
            self._glow_timer.stop()
        self.update()

    def set_heat(self, heat: dict):
        self._heat = dict(heat)
        self.update()

    def set_glow_opacity(self, value: float):
        self._glow_opacity = max(0.0, min(1.0, value))
        if self._mode == "rgb":
            self.update()

    def set_key_colors(self, colors):
        """设备灯效预览:传入 {code: (r,g,b)} 覆盖键帽颜色;传 None 恢复热力图/背光模式。"""
        self._key_colors = None if colors is None else {k: tuple(v) for k, v in colors.items()}
        self.update()

    def clear_key_colors(self):
        self._key_colors = None
        self.update()

    def set_labels(self, labels, hide_secondary: bool = False):
        """覆盖键帽主刻字;labels 为 {code: text},传 None 恢复默认。"""
        self._labels = None if labels is None else dict(labels)
        self._hide_secondary = bool(hide_secondary)
        self.update()

    def set_selection(self, codes, color=(92, 225, 230), dim_unselected: bool = False):
        """高亮一组按键(框选/数字小键盘层),传空集合清除。"""
        self._selection = set(codes or [])
        self._selection_color = tuple(color)
        self._dim_unselected = bool(dim_unselected)
        self.update()

    def mousePressEvent(self, event):
        key = self.key_at(event.position())
        if key is not None:
            self.key_pressed.emit(key.code)
        super().mousePressEvent(event)

    def key_at(self, pos):
        """返回坐标 pos 下的 Key,未命中返回 None。"""
        pitch = self.width() / 15.0
        gap = max(4.0, pitch * 0.12)
        for k in ALL_KEYS:
            x = k.x * pitch + gap * 0.5
            y = k.y * pitch + gap * 0.5
            kw = k.w * pitch - gap
            kh = pitch - gap
            if QRectF(x, y, kw, kh).contains(pos):
                return k
        return None

    def flash_key(self, code: str):
        """点亮指定键 150ms(本地敲击或设备事件)。"""
        if code not in KEYMAP:
            return
        self._pressed.add(code)
        timer = self._timers.get(code)
        if timer is None:
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.timeout.connect(lambda c=code: self._release(c))
            self._timers[code] = timer
        timer.start(PRESS_MS)
        self.update()

    def _release(self, code: str):
        self._pressed.discard(code)
        self.update()

    # ---------- 尺寸 ----------
    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, w: int) -> int:
        return int(round(5 * (w / 15.0) + 6))

    def sizeHint(self) -> QSize:
        return QSize(1000, self.heightForWidth(1000))

    def minimumSizeHint(self) -> QSize:
        return QSize(480, self.heightForWidth(480))

    # ---------- 动画 ----------
    def _tick_glow(self):
        self._glow_phase = (self._glow_phase + 0.05) % 6.0
        self.update()

    def _glow_image(self, w: int, h: int) -> QImage:
        gw, gh = max(8, w // 8), max(8, h // 8)
        if self._glow_cache is not None and self._glow_cache[0] == (gw, gh):
            return self._glow_cache[1]
        img = QImage(gw, gh, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(Qt.GlobalColor.transparent)
        ip = QPainter(img)
        ip.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(0, 0, gw, gh)
        cg = QConicalGradient(rect.center(), 210.0)
        stops = ["#ff5f9e", "#ffb547", "#4ade80", "#38bdf8", "#8b5cf6", "#ff5f9e"]
        for i, c in enumerate(stops):
            cg.setColorAt(i / (len(stops) - 1), QColor(c))
        ip.fillRect(rect, QBrush(cg))
        ip.end()
        img = _box_blur(img, 2)
        self._glow_cache = ((gw, gh), img)
        return img

    # ---------- 绘制 ----------
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        w, h = self.width(), self.height()
        pitch = w / 15.0
        gap = max(4.0, pitch * 0.12)
        radius = max(4.0, pitch * 0.143)
        scale = pitch / 70.0
        if self._mode == "rgb" and self._key_colors is None:
            self._paint_glow(p, w, h)
        for k in ALL_KEYS:
            if self._dim_unselected and self._selection and k.code not in self._selection:
                p.setOpacity(0.32)
            else:
                p.setOpacity(1.0)
            self._paint_key(p, k, pitch, gap, radius, scale)
        p.setOpacity(1.0)
        if self._selection:
            col = self._selection_color
            for k in ALL_KEYS:
                if k.code not in self._selection:
                    continue
                x = k.x * pitch + gap * 0.5
                y = k.y * pitch + gap * 0.5
                kw = k.w * pitch - gap
                kh = pitch - gap
                rect = QRectF(x, y, kw, kh)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(col[0], col[1], col[2], 34))
                p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), max(1.0, radius - 1), max(1.0, radius - 1))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(QColor(col[0], col[1], col[2], 235), max(1.6, 2.0 * scale)))
                p.drawRoundedRect(rect.adjusted(0.8, 0.8, -0.8, -0.8), radius, radius)

    def _paint_glow(self, p: QPainter, w: int, h: int):
        t = 0.5 - 0.5 * math.cos(self._glow_phase * 2 * math.pi / 6.0)
        drift = (0.42 + 0.26 * t) / 0.55
        opacity = max(0.0, min(1.0, self._glow_opacity * drift))
        if opacity <= 0.001:
            return
        img = self._glow_image(w, h)
        target = QRectF(30, 16, w - 60, h - 20).adjusted(-26, -26, 26, 26)
        scale = 0.96 + 0.09 * t
        p.save()
        p.setOpacity(opacity)
        p.translate(target.center())
        p.scale(scale, scale)
        p.translate(-target.center())
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        p.drawImage(target, img)
        p.restore()

    def _soft_shadow(self, p: QPainter, rect: QRectF, layers):
        p.setPen(Qt.PenStyle.NoPen)
        for expand, alpha in layers:
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRoundedRect(rect.adjusted(-expand, -expand, expand, expand), 12, 12)

    def _paint_key(self, p: QPainter, k, pitch: float, gap: float, radius: float, scale: float):
        x = k.x * pitch + gap * 0.5
        y = k.y * pitch + gap * 0.5
        kw = k.w * pitch - gap
        kh = pitch - gap
        pressed = k.code in self._pressed
        device = self._key_colors is not None
        dcol = self._key_colors.get(k.code, (0, 0, 0)) if device else (0, 0, 0)
        lit = device and (dcol[0] or dcol[1] or dcol[2])
        rgb = self._mode == "rgb" or device
        hue = (theme.RGB_HUE_BASE + k.x * theme.RGB_HUE_X_STEP + k.y * theme.RGB_HUE_Y_STEP) % 360
        dy = theme.PRESSED_OFFSET_Y * scale if pressed else 0.0
        rect = QRectF(x, y + dy, kw, kh)

        if pressed:
            self._soft_shadow(p, rect.translated(0, 4 * scale), [(1.5 * scale, 40), (3.5 * scale, 22)])
            ext = 1 * scale
        else:
            self._soft_shadow(p, rect.translated(0, 9 * scale), [(2.0 * scale, 42), (5.0 * scale, 26), (8.0 * scale, 14)])
            ext = 4 * scale

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#04060a"))
        p.drawRoundedRect(QRectF(x, y + dy + ext, kw, kh), radius, radius)

        body = rounded_path(rect, radius)
        g = QLinearGradient(0, rect.top(), 0, rect.bottom())
        if rgb:
            g.setColorAt(0.0, QColor("#1d2434"))
            g.setColorAt(0.6, QColor("#141a27"))
            g.setColorAt(1.0, QColor("#0d121c"))
        else:
            g.setColorAt(0.0, QColor("#232938"))
            g.setColorAt(0.55, QColor("#181d29"))
            g.setColorAt(1.0, QColor("#12161f"))
        p.fillPath(body, QBrush(g))

        p.save()
        p.setClipPath(body)
        glint = QRectF(rect.left(), rect.top(), rect.width(), rect.height() * 0.42)
        gg = QLinearGradient(0, glint.top(), 0, glint.bottom())
        gg.setColorAt(0.0, QColor(255, 255, 255, 26))
        gg.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillRect(glint, QBrush(gg))

        tint_rect = rect.adjusted(1, 1, -1, -1)
        tint_radius = max(1.0, radius - 1)
        p.setPen(Qt.PenStyle.NoPen)
        if device:
            if lit:
                p.setBrush(QColor(dcol[0], dcol[1], dcol[2], 235))
                p.drawRoundedRect(tint_rect, tint_radius, tint_radius)
        elif rgb:
            tg = QLinearGradient(0, rect.top(), 0, rect.bottom())
            tg.setColorAt(0.0, QColor.fromHslF(hue / 360.0, 1.0, 0.72, 0.55))
            tg.setColorAt(1.0, QColor.fromHslF(hue / 360.0, 1.0, 0.50, 0.22))
            p.setBrush(QBrush(tg))
            p.drawRoundedRect(tint_rect, tint_radius, tint_radius)
        else:
            heat = self._heat.get(k.code, 0.15)
            col = qcolor(theme.heat_color(heat))
            col.setAlphaF(max(0.0, min(1.0, theme.TINT_OP_BASE + heat * theme.TINT_OP_SLOPE)))
            p.setBrush(col)
            p.drawRoundedRect(tint_rect, tint_radius, tint_radius)
        if pressed:
            p.setBrush(QColor(255, 255, 255, 34))
            p.drawRoundedRect(tint_rect, tint_radius, tint_radius)
        p.restore()

        if device:
            if lit:
                for width, alpha in ((10 * scale, 0.10), (4 * scale, 0.24)):
                    p.setPen(QPen(QColor(dcol[0], dcol[1], dcol[2], int(255 * alpha)), width))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.drawRoundedRect(rect, radius, radius)
        elif rgb:
            glow = QColor.fromHslF(hue / 360.0, 0.95, 0.55, 1.0)
            for width, alpha in ((12 * scale, 0.06), (6 * scale, 0.12), (2.5 * scale, 0.26)):
                p.setPen(QPen(QColor(glow.red(), glow.green(), glow.blue(), int(255 * alpha)), width))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(rect, radius, radius)
        if pressed:
            for width, alpha in ((10 * scale, 0.14), (4 * scale, 0.30)):
                p.setPen(QPen(QColor(92, 225, 230, int(255 * alpha)), width))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(rect, radius, radius)

        hl = QColor(255, 255, 255, 41 if rgb else 36)
        p.setPen(QPen(hl, 1))
        p.drawLine(QPointF(rect.left() + radius * 0.7, rect.top() + 1), QPointF(rect.right() - radius * 0.7, rect.top() + 1))

        if device:
            border = QColor(dcol[0], dcol[1], dcol[2], 150) if lit else QColor(255, 255, 255, 22)
        elif rgb:
            border = QColor.fromHslF(hue / 360.0, 0.95, 0.65, 0.55)
        else:
            border = QColor(255, 255, 255, 22)
        p.setPen(QPen(border, 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)

        self._paint_labels(p, k, rect, pitch, scale, rgb)

    def _paint_labels(self, p: QPainter, k, rect: QRectF, pitch: float, scale: float, rgb: bool):
        if self._labels is not None:
            text = self._labels.get(k.code, k.main)
            if not text:
                return
            if len(text) <= 2:
                fs, weight = pitch * 0.30, QFont.Weight.DemiBold
            elif len(text) <= 4:
                fs, weight = pitch * 0.21, QFont.Weight.DemiBold
            else:
                fs, weight = pitch * 0.155, QFont.Weight.Medium
            p.setFont(font(fs, weight))
            tr = QRectF(rect)
            p.setPen(QColor(0, 0, 0, 165))
            p.drawText(tr.translated(0, 1), Qt.AlignmentFlag.AlignCenter, text)
            p.setPen(QColor(238, 243, 250, 242))
            p.drawText(tr, Qt.AlignmentFlag.AlignCenter, text)
            return
        is_arrow = bool(k.nav) and len(k.nav) == 1
        if k.nav:
            fs = pitch * (0.18 if is_arrow else 0.155)
            f = font(fs, QFont.Weight.DemiBold)
            fm = QFontMetricsF(f)
            tw = fm.horizontalAdvance(k.nav)
            pad_x = 4 * scale
            bw = tw + pad_x * 2
            bh = fm.height() + 1 * scale
            bx = rect.left() + 3 * scale
            by = rect.top() + (2 if is_arrow else 3) * scale
            badge = QRectF(bx, by, bw, bh)
            p.setPen(QPen(QColor(255, 255, 255, 89) if rgb else QColor(255, 140, 100, 153), 1))
            p.setBrush(QColor(0, 0, 0, 77) if rgb else QColor(255, 107, 69, 77))
            p.drawRoundedRect(badge, 4 * scale, 4 * scale)
            p.setFont(f)
            p.setPen(QColor("#ffd9b8"))
            p.drawText(badge, Qt.AlignmentFlag.AlignCenter, k.nav)
        elif k.sub:
            f = font(pitch * 0.165, QFont.Weight.DemiBold)
            fm = QFontMetricsF(f)
            p.setFont(f)
            sx = rect.left() + 6 * scale
            sy = rect.top() + 5 * scale + fm.ascent()
            p.setPen(QColor(0, 0, 0, 128))
            p.drawText(QPointF(sx, sy + 1), k.sub)
            p.setPen(QColor(255, 255, 255, 191 if rgb else 128))
            p.drawText(QPointF(sx, sy), k.sub)

        if k.main:
            if k.style == "small":
                fs, weight = pitch * 0.185, QFont.Weight.Medium
            elif k.style == "tiny":
                fs, weight = pitch * 0.175, QFont.Weight.Medium
            else:
                fs, weight = pitch * 0.30, QFont.Weight.DemiBold
            p.setFont(font(fs, weight))
            tr = QRectF(rect)
            if k.nav:
                tr = tr.adjusted(0, pitch * 0.11, 0, 0)
            p.setPen(QColor(0, 0, 0, 165))
            p.drawText(tr.translated(0, 1), Qt.AlignmentFlag.AlignCenter, k.main)
            p.setPen(QColor(238, 243, 250, 242))
            p.drawText(tr, Qt.AlignmentFlag.AlignCenter, k.main)
