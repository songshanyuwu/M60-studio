# -*- coding: utf-8 -*-
"""M60 Studio 应用入口。"""
from __future__ import annotations

import sys

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from . import theme
from .mainwindow import MainWindow


def _build_palette() -> QPalette:
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(theme.BG))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(theme.TEXT))
    pal.setColor(QPalette.ColorRole.Base, QColor(theme.BASE_BG))
    pal.setColor(QPalette.ColorRole.Text, QColor(theme.TEXT))
    pal.setColor(QPalette.ColorRole.Button, QColor(theme.DIALOG_BG))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(theme.TEXT))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(theme.ACCENT))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor(theme.ON_ACCENT))
    return pal


def apply_palette(app=None) -> None:
    app = app or QApplication.instance()
    if app is not None:
        app.setPalette(_build_palette())


theme.subscribe(apply_palette)


def create_app(argv=None) -> QApplication:
    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName("M60 Studio")
    app.setApplicationDisplayName("M60 Studio")
    app.setStyle("Fusion")
    apply_palette(app)
    return app


def main(argv=None):
    app = create_app(argv)
    win = MainWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
