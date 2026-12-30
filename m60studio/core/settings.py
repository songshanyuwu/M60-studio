# -*- coding: utf-8 -*-
"""应用偏好设置:~/Library/Application Support/M60Studio/settings.json"""
from __future__ import annotations

import json
import os

from .stats import data_root

DEFAULTS = {
    "auto_connect": True,
    "notify": True,
    "sound": True,
    "led_alert": True,
    "start_page": "stats",
    "theme": "dark",
    "typing_sound": "blue",
}


def settings_path() -> str:
    return os.path.join(data_root(), "settings.json")


class SettingsStore:
    def __init__(self, path: str = None):
        self.path = path or settings_path()
        self._data = dict(DEFAULTS)
        self.load()

    def load(self):
        self._data = dict(DEFAULTS)
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                for k in DEFAULTS:
                    if k in loaded:
                        self._data[k] = loaded[k]
        except (OSError, ValueError):
            pass
        return self._data

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False, indent=1)
        except OSError:
            pass

    def get(self, key: str, default=None):
        return self._data.get(key, DEFAULTS.get(key, default))

    def set(self, key: str, value):
        if key in DEFAULTS:
            self._data[key] = value
            self.save()

    def as_dict(self) -> dict:
        return dict(self._data)

    def replace(self, data: dict):
        if not isinstance(data, dict):
            return
        for k in DEFAULTS:
            if k in data:
                self._data[k] = data[k]
        self.save()
