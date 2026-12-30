# -*- coding: utf-8 -*-
"""打字统计数据层:NVM 热力图解码、本地按日存档、时间范围聚合、WPM/专注计时。"""
from __future__ import annotations

import datetime
import json
import os
import struct
import time

from ..keyboard_layout import ALL_KEYS, KEYMAP

# M60 矩阵索引 → 键位顺序(来自 driver/keyboard/model/m60.py 的 COORDS)
COORDS = (
    0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13,
    27, 26, 25, 24, 23, 22, 21, 20, 19, 18, 17, 16, 15, 14,
    28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40,
    52, 51, 50, 49, 48, 47, 46, 45, 44, 43, 42, 41,
    53, 54, 55, 56, 57, 58, 59, 60,
)
MATRIX_TO_CODE = {COORDS[i]: ALL_KEYS[i].code for i in range(min(len(COORDS), len(ALL_KEYS)))}
NVM_SIZE = 272
NVM_MAGIC = 0x424B5950


def today_str() -> str:
    return datetime.date.today().isoformat()


def decode_nvm(raw: bytes) -> dict:
    """解码 NVM:前 4 个 uint32 为头部(magic/ble_id/...),后 64 个为按键计数。"""
    if len(raw) < NVM_SIZE:
        raise ValueError("NVM 数据长度不足: %d" % len(raw))
    vals = struct.unpack("<68I", raw[:NVM_SIZE])
    if vals[0] != NVM_MAGIC:
        raise ValueError("NVM 魔数不匹配: 0x%08X" % vals[0])
    counts = {}
    for idx in range(64):
        code = MATRIX_TO_CODE.get(idx)
        if code:
            counts[code] = int(vals[4 + idx])
    return {"ble_id": vals[1], "counts": counts}


def normalize_heat(counts: dict) -> dict:
    if not counts:
        return {}
    peak = max(counts.values())
    if peak <= 0:
        return {}
    return {k: v / float(peak) for k, v in counts.items() if v > 0}


def key_label(code: str) -> str:
    if code == "Space":
        return "空格"
    key = KEYMAP.get(code)
    if key is not None and key.main:
        return key.main
    return code


def data_root() -> str:
    override = os.environ.get("M60STUDIO_DATA_DIR")
    if override:
        return override
    return os.path.expanduser("~/Library/Application Support/M60Studio")


def default_dir() -> str:
    return os.path.join(data_root(), "stats")


def _empty_day(date_str: str) -> dict:
    return {
        "date": date_str,
        "keys": {},
        "heat": {},
        "heat_source": "",
        "heat_synced_at": "",
        "hours": [0] * 24,
        "backspace": 0,
        "enter": 0,
        "focus_seconds": 0,
        "wpm": 0,
        "pomodoro": 0,
        "pomodoro_seconds": 0,
    }


class StatsStore:
    """按日 JSON 存档:~/Library/Application Support/M60Studio/stats/YYYY-MM-DD.json"""

    def __init__(self, directory: str = None):
        self.dir = directory or default_dir()
        os.makedirs(self.dir, exist_ok=True)
        self._days = {}
        self._dirty = set()
        self._any_cache = False

    def _path(self, date_str: str) -> str:
        return os.path.join(self.dir, date_str + ".json")

    def load_day(self, date_str: str) -> dict:
        if date_str in self._days:
            return self._days[date_str]
        data = _empty_day(date_str)
        try:
            with open(self._path(date_str), "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                for k in data:
                    if k in loaded:
                        data[k] = loaded[k]
        except (OSError, ValueError):
            pass
        hours = list(data.get("hours") or [])
        data["hours"] = (hours + [0] * 24)[:24]
        if not isinstance(data.get("keys"), dict):
            data["keys"] = {}
        if not isinstance(data.get("heat"), dict):
            data["heat"] = {}
        self._days[date_str] = data
        return data

    def save_day(self, date_str: str):
        data = self._days.get(date_str)
        if data is None:
            return
        path = self._path(date_str)
        tmp = path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
            os.replace(tmp, path)
        except OSError:
            pass
        self._dirty.discard(date_str)

    def flush(self):
        for date_str in list(self._dirty):
            self.save_day(date_str)

    def _touch(self, date_str: str):
        self._dirty.add(date_str)
        self._any_cache = True

    def record_key(self, code: str, date_str: str = None) -> dict:
        date_str = date_str or today_str()
        day = self.load_day(date_str)
        day["keys"][code] = day["keys"].get(code, 0) + 1
        if code == "Backspace":
            day["backspace"] += 1
        elif code == "Enter":
            day["enter"] += 1
        self._touch(date_str)
        return day

    def record_hour(self, hour: int, wpm: int, date_str: str = None):
        date_str = date_str or today_str()
        day = self.load_day(date_str)
        if 0 <= hour < 24 and wpm > 0:
            day["hours"][hour] = max(day["hours"][hour], int(wpm))
            self._touch(date_str)

    def record_wpm(self, wpm: int, date_str: str = None):
        date_str = date_str or today_str()
        day = self.load_day(date_str)
        if wpm > 0:
            day["wpm"] = int(wpm)
            self._touch(date_str)

    def record_focus_delta(self, seconds: float, date_str: str = None):
        if seconds <= 0:
            return
        date_str = date_str or today_str()
        day = self.load_day(date_str)
        day["focus_seconds"] = int(day["focus_seconds"] + seconds)
        self._touch(date_str)

    def record_pomodoro(self, seconds: float, date_str: str = None):
        date_str = date_str or today_str()
        day = self.load_day(date_str)
        day["pomodoro"] = int(day.get("pomodoro", 0)) + 1
        day["pomodoro_seconds"] = int(day.get("pomodoro_seconds", 0) + max(0, seconds))
        self._touch(date_str)
        return day

    def set_heat(self, counts: dict, source: str = "nvm", date_str: str = None):
        date_str = date_str or today_str()
        day = self.load_day(date_str)
        day["heat"] = {k: int(v) for k, v in counts.items() if v > 0}
        day["heat_source"] = source
        day["heat_synced_at"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        self._touch(date_str)

    def has_any_data(self) -> bool:
        """是否存在任意一天的真实统计记录(用于决定是否展示演示数据)。"""
        if self._any_cache:
            return True
        if any(self._has_content(day) for day in self._days.values()):
            self._any_cache = True
            return True
        try:
            names = os.listdir(self.dir)
        except OSError:
            return False
        for name in names:
            if not name.endswith(".json"):
                continue
            try:
                with open(os.path.join(self.dir, name), "r", encoding="utf-8") as f:
                    loaded = json.load(f)
            except (OSError, ValueError):
                continue
            if isinstance(loaded, dict) and self._has_content(loaded):
                self._any_cache = True
                return True
        return False

    @staticmethod
    def _has_content(day: dict) -> bool:
        return bool(day.get("keys") or day.get("heat") or day.get("focus_seconds")
                    or any(day.get("hours") or []) or day.get("pomodoro"))

    def dates_in_range(self, start: datetime.date, end: datetime.date):
        out = []
        d = start
        while d <= end:
            out.append(d.isoformat())
            d += datetime.timedelta(days=1)
        return out

    def aggregate(self, start: datetime.date, end: datetime.date) -> dict:
        dates = self.dates_in_range(start, end)
        days = [self.load_day(d) for d in dates]
        keys = {}
        base_heat = {}
        hours_sum = [0] * 24
        backspace = enter = focus = 0
        wpm = 0
        pomodoro = pomodoro_seconds = 0
        has_data = False
        heat_source = ""
        heat_synced_at = ""
        for day in days:
            if self._has_content(day):
                has_data = True
            for k, v in day["keys"].items():
                keys[k] = keys.get(k, 0) + v
            if day["heat"]:
                base_heat = dict(day["heat"])
                heat_source = day.get("heat_source", "") or heat_source
                heat_synced_at = day.get("heat_synced_at", "") or heat_synced_at
            for i, v in enumerate(day["hours"]):
                hours_sum[i] += v
            backspace += day["backspace"]
            enter += day["enter"]
            focus += day["focus_seconds"]
            pomodoro += int(day.get("pomodoro", 0))
            pomodoro_seconds += int(day.get("pomodoro_seconds", 0))
            if day["wpm"]:
                wpm = day["wpm"]
        heat = dict(base_heat)
        for k, v in keys.items():
            heat[k] = heat.get(k, 0) + v
        n = max(1, len(days))
        hours = [int(round(v / float(n))) for v in hours_sum]
        return {
            "dates": dates,
            "keys": keys,
            "heat": heat,
            "heat_source": heat_source,
            "heat_synced_at": heat_synced_at,
            "hours": hours,
            "backspace": backspace,
            "enter": enter,
            "focus_seconds": focus,
            "wpm": wpm,
            "pomodoro": pomodoro,
            "pomodoro_seconds": pomodoro_seconds,
            "has_data": has_data,
        }


class TypingMeter:
    """本地实时打字计量:60 秒滑动窗口 WPM + 连续打字时长。"""

    def __init__(self, window: float = 60.0, idle_gap: float = 60.0):
        self.window = window
        self.idle_gap = idle_gap
        self._times = []
        self._last_key = None
        self._session_seconds = 0.0

    def _prune(self, now: float):
        cutoff = now - self.window
        while self._times and self._times[0] < cutoff:
            self._times.pop(0)

    def add(self, now: float = None) -> dict:
        now = time.time() if now is None else now
        self._times.append(now)
        self._prune(now)
        delta = 0.0
        if self._last_key is not None and now - self._last_key <= self.idle_gap:
            delta = now - self._last_key
            self._session_seconds += delta
        else:
            self._session_seconds = 0.0
        self._last_key = now
        return {"wpm": self.wpm(now), "delta": delta, "session_seconds": self._session_seconds}

    def wpm(self, now: float = None) -> int:
        now = time.time() if now is None else now
        self._prune(now)
        if len(self._times) < 2:
            return 0
        span = max(1.0, min(self.window, now - self._times[0]))
        return int(round((len(self._times) / 5.0) / (span / 60.0)))

    def session_minutes(self) -> int:
        return int(self._session_seconds // 60)
