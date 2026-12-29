# -*- coding: utf-8 -*-
"""占位页:尚未实现的模块。"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QVBoxLayout, QWidget

from .. import theme
from ..widgets.common import Card, make_label


class PlaceholderPage(QWidget):
    def __init__(self, title: str, milestone: str, desc: str, parent=None):
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 22, 24, 24)
        root.addWidget(make_label(title, 22, QFont.Weight.DemiBold, spacing=0.2))
        root.addSpacing(8)
        card = Card()
        cl = QVBoxLayout(card)
        cl.setContentsMargins(24, 24, 24, 24)
        cl.setSpacing(8)
        cl.addWidget(make_label(milestone, 12, QFont.Weight.DemiBold, theme.ACCENT, spacing=0.4))
        cl.addWidget(make_label(desc, 12.5, QFont.Weight.Normal, theme.SECONDARY))
        cl.addStretch(1)
        root.addWidget(card, 1)
