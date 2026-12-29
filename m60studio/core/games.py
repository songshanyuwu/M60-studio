# -*- coding: utf-8 -*-
"""LED 小游戏元数据、按键映射与最高分存档。"""
from __future__ import annotations

import json
import os

from ..keyboard_layout import ALL_KEYS
from .stats import COORDS, data_root

GAMES = [
    {
        "key": "whack",
        "name": "打地鼠",
        "desc": "9 个洞随机亮起，按对应键敲击，3 条命",
        "howto": "洞位对应 1 2 3 / Q W E / A S D。绿色地鼠亮起时按对应键，命中得分，等级越高亮得越快；错过 3 次结束。",
    },
    {
        "key": "simon",
        "name": "Simon Says",
        "desc": "记住并复现 LED 颜色序列，每轮加长",
        "howto": "4 个颜色垫对应 1 2 3 4。先看 LED 依次闪烁，再按相同顺序复现；每过一轮序列加长一个，按错结束。",
    },
    {
        "key": "reaction",
        "name": "反应速度",
        "desc": "LED 亮起瞬间按下对应键，记录毫秒",
        "howto": "等待随机时间后某个键会亮绿，立刻按下对应键；记录反应毫秒数，抢跑或超时结束。",
        "lower_is_better": True,
    },
    {
        "key": "combo",
        "name": "极速连击",
        "desc": "30 秒内连续敲击亮起的键，冲击最高连击",
        "howto": "随机按键亮绿时立刻按下；命中得分并刷新连击，按错会扣 1 条命；30 秒结束或 3 条命耗尽。",
    },
    {
        "key": "rhythm",
        "name": "节奏点击",
        "desc": "跟随节拍按下亮起的键，考验节奏感",
        "howto": "每拍会有一个键亮绿，在亮起后的短暂窗口内按下它；命中得分，错过或按错扣 1 条命，共 20 拍。",
    },
    {
        "key": "memory",
        "name": "灯阵记忆",
        "desc": "记住同时亮起的 3×3 灯阵，再全部按出",
        "howto": "3×3 灯阵中若干键会同时亮起约 1.2 秒，熄灭后按下所有亮过的键（顺序不限）；每轮增加一个键，按错或超时结束。",
    },
    {
        "key": "count",
        "name": "数灯",
        "desc": "数出同时亮起的灯数，按数字键作答",
        "howto": "若干键会同时亮起约 0.9 秒，熄灭后按数字行 1–9 回答亮灯数量；共 10 轮，答错扣 1 条命。",
    },
    {
        "key": "odd",
        "name": "找不同",
        "desc": "4 个颜色垫中找出颜色不同的那个",
        "howto": "4 个颜色垫对应 1 2 3 4，其中 3 个同色、1 个异色；按下异色键得分，等级越高时间越短，错按或超时扣 1 条命。",
    },
    {
        "key": "multi",
        "name": "多目标",
        "desc": "同时点亮 3 个键，30 秒内全部按下",
        "howto": "3 个键同时亮绿，依次按下它们完成一组；按错扣 1 条命，30 秒内完成组数越多越好。",
    },
    {
        "key": "lightsout",
        "name": "灭灯",
        "desc": "3×3 灯阵，按一个键会翻转自己和上下左右",
        "howto": "3×3 灯阵对应 1 2 3 / Q W E / A S D。按下任意键会翻转它自己和上下左右相邻键；把所有灯熄灭即完成，步数越少得分越高。",
    },
    {
        "key": "race",
        "name": "极速十连",
        "desc": "连续 10 个随机键，记录总用时毫秒",
        "howto": "随机键亮绿后立刻按下，连续完成 10 个；记录总用时（毫秒），按错或超时结束，用时越短越好。",
        "lower_is_better": True,
    },
]

WHACK_KEYS = ["Digit1", "Digit2", "Digit3", "KeyQ", "KeyW", "KeyE", "KeyA", "KeyS", "KeyD"]
SIMON_KEYS = ["Digit1", "Digit2", "Digit3", "Digit4"]
SIMON_COLORS = [(92, 225, 230), (167, 139, 250), (255, 107, 69), (52, 211, 153)]
REACTION_KEYS = ["Digit1", "Digit2", "Digit3", "Digit4", "KeyQ", "KeyW", "KeyE", "KeyR"]

GRID_KEYS = WHACK_KEYS
GRID_NEIGHBORS = {
    0: (1, 3), 1: (0, 2, 4), 2: (1, 5),
    3: (0, 4, 6), 4: (1, 3, 5, 7), 5: (2, 4, 8),
    6: (3, 7), 7: (4, 6, 8), 8: (5, 7),
}
COMBO_KEYS = [
    "Digit1", "Digit2", "Digit3", "Digit4", "Digit5", "Digit6", "Digit7", "Digit8", "Digit9", "Digit0",
    "KeyQ", "KeyW", "KeyE", "KeyR", "KeyT", "KeyY", "KeyU", "KeyI", "KeyO", "KeyP",
    "KeyA", "KeyS", "KeyD", "KeyF", "KeyG", "KeyH", "KeyJ", "KeyK", "KeyL",
]
RHYTHM_KEYS = ["Digit1", "Digit2", "Digit3", "Digit4"]
COUNT_KEYS = ["Digit1", "Digit2", "Digit3", "Digit4", "Digit5", "Digit6", "Digit7", "Digit8", "Digit9"]
ODD_KEYS = ["Digit1", "Digit2", "Digit3", "Digit4"]
ODD_COLORS = [(92, 225, 230), (167, 139, 250), (255, 107, 69), (52, 211, 153)]
MULTI_KEYS = COMBO_KEYS
LIGHTSOUT_KEYS = GRID_KEYS
RACE_KEYS = COMBO_KEYS

COLOR_GREEN = (52, 211, 153)
COLOR_RED = (255, 90, 54)
COLOR_CYAN = (92, 225, 230)
COLOR_WARM = (255, 107, 69)
COLOR_VIOLET = (167, 139, 250)
COLOR_DIM = (28, 36, 52)

# 键位 code → 矩阵/LED 索引(固件 LED 索引按矩阵扫描顺序)
KEY_INDEX = {ALL_KEYS[i].code: COORDS[i] for i in range(min(len(COORDS), len(ALL_KEYS)))}


def key_index(code: str) -> int:
    return KEY_INDEX.get(code, -1)


def game_meta(key: str) -> dict:
    for game in GAMES:
        if game["key"] == key:
            return game
    return GAMES[0]


def lower_is_better(key: str) -> bool:
    return bool(game_meta(key).get("lower_is_better", False))


def scores_path() -> str:
    return os.path.join(data_root(), "game_scores.json")


class ScoreStore:
    def __init__(self, path: str = None):
        self.path = path or scores_path()
        self._scores = self._load()

    def _load(self) -> dict:
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return {str(k): v for k, v in data.items()}
        except (OSError, ValueError):
            pass
        return {}

    def best(self, game: str):
        return self._scores.get(game)

    def update(self, game: str, value, higher_is_better: bool = True):
        current = self._scores.get(game)
        if current is None or (value > current if higher_is_better else value < current):
            self._scores[game] = value
            self._save()
            return True
        return False

    def _save(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self._scores, f, ensure_ascii=False, indent=1)
        except OSError:
            pass
