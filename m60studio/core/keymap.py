# -*- coding: utf-8 -*-
"""Qt 键码 → JS KeyboardEvent.code 映射(用于本机敲击高亮)。"""
from __future__ import annotations

from PySide6.QtCore import Qt

_SPECIAL = {
    Qt.Key.Key_Space: "Space",
    Qt.Key.Key_Return: "Enter",
    Qt.Key.Key_Enter: "Enter",
    Qt.Key.Key_Backspace: "Backspace",
    Qt.Key.Key_Tab: "Tab",
    Qt.Key.Key_CapsLock: "CapsLock",
    Qt.Key.Key_QuoteLeft: "Backquote",
    Qt.Key.Key_Minus: "Minus",
    Qt.Key.Key_Equal: "Equal",
    Qt.Key.Key_BracketLeft: "BracketLeft",
    Qt.Key.Key_BracketRight: "BracketRight",
    Qt.Key.Key_Backslash: "Backslash",
    Qt.Key.Key_Semicolon: "Semicolon",
    Qt.Key.Key_Apostrophe: "Quote",
    Qt.Key.Key_Comma: "Comma",
    Qt.Key.Key_Period: "Period",
    Qt.Key.Key_Slash: "Slash",
    Qt.Key.Key_Shift: "ShiftLeft",
    Qt.Key.Key_Control: "ControlLeft",
    Qt.Key.Key_Alt: "AltLeft",
    Qt.Key.Key_Meta: "MetaLeft",
}


def qt_key_to_code(event) -> str:
    key = event.key()
    if Qt.Key.Key_A <= key <= Qt.Key.Key_Z:
        return "Key" + chr(key)
    if Qt.Key.Key_0 <= key <= Qt.Key.Key_9:
        return "Digit" + chr(key)
    return _SPECIAL.get(key, "")
