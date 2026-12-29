# -*- coding: utf-8 -*-
"""固件键位图层数据:由 M60-Keyboard/firmware-config/code.py 的 keymap 解析生成。"""
from __future__ import annotations

import json
import os

from ..keyboard_layout import ALL_KEYS

_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "layers.json")


def _load():
    try:
        with open(_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        layers = data.get("layers") or []
        names = data.get("names") or []
        if layers:
            return layers, names
    except (OSError, ValueError):
        pass
    return [[k.main or k.code for k in ALL_KEYS]], ["普通输入"]


LAYERS, LAYER_NAMES = _load()
LAYER_COUNT = len(LAYERS)


def layer_name(index: int) -> str:
    if 0 <= index < len(LAYER_NAMES):
        return LAYER_NAMES[index]
    return "Layer %d" % index


def layer_labels(index: int) -> dict:
    """返回 {code: 该层动作显示文本}。"""
    if not (0 <= index < len(LAYERS)):
        return {}
    layer = LAYERS[index]
    return {ALL_KEYS[i].code: layer[i] for i in range(min(len(ALL_KEYS), len(layer)))}


def layer_active_codes(index: int) -> set:
    """该层中非透明(实际生效)的按键 code 集合。"""
    if not (0 <= index < len(LAYERS)):
        return set()
    layer = LAYERS[index]
    return {
        ALL_KEYS[i].code
        for i in range(min(len(ALL_KEYS), len(layer)))
        if layer[i] not in ("—", "___", "", "NO")
    }


def key_actions(code: str) -> list:
    """某个键在 5 个图层中的动作列表。"""
    out = []
    for i in range(LAYER_COUNT):
        labels = layer_labels(i)
        out.append(labels.get(code, "—"))
    return out
