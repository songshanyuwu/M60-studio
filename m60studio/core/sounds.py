"""打字敲击音效:运行时合成几种键帽音色的短 WAV,并用 QSoundEffect 播放。"""
import math
import os
import random
import struct
import wave

from .stats import data_root

SAMPLE_RATE = 44100

TYPING_SOUNDS = [
    ("off", "关闭"),
    ("blue", "青轴 · 清脆"),
    ("red", "红轴 · 沉稳"),
    ("membrane", "薄膜 · 轻快"),
    ("wood", "木鱼 · 空灵"),
]
SOUND_KEYS = [k for k, _ in TYPING_SOUNDS]
SOUND_LABELS = dict(TYPING_SOUNDS)


def _env(t: float, tau: float) -> float:
    return math.exp(-t / max(tau, 1e-5))


def _synth(key: str):
    """返回 (时长秒, 采样列表[-1,1])。"""
    durations = {"blue": 0.062, "red": 0.085, "membrane": 0.05, "wood": 0.11}
    dur = durations.get(key, 0.06)
    n = int(SAMPLE_RATE * dur)
    rng = random.Random({"blue": 11, "red": 22, "membrane": 33, "wood": 44}.get(key, 0))
    out = []
    for i in range(n):
        t = i / SAMPLE_RATE
        noise = rng.uniform(-1.0, 1.0)
        if key == "blue":
            # 青轴:高频清脆 + 触底短促金属感
            v = noise * _env(t, 0.0035) * 0.85
            v += math.sin(2 * math.pi * 1900 * t) * _env(t, 0.010) * 0.45
            v += math.sin(2 * math.pi * 3200 * t) * _env(t, 0.006) * 0.25
            if t > 0.030:
                tr = t - 0.030
                v += noise * _env(tr, 0.003) * 0.35
                v += math.sin(2 * math.pi * 2400 * tr) * _env(tr, 0.006) * 0.2
        elif key == "red":
            # 红轴:低沉 thock
            v = math.sin(2 * math.pi * 165 * t) * _env(t, 0.024) * 0.9
            v += math.sin(2 * math.pi * 470 * t) * _env(t, 0.010) * 0.35
            v += noise * _env(t, 0.006) * 0.42
            if t > 0.036:
                tr = t - 0.036
                v += math.sin(2 * math.pi * 130 * tr) * _env(tr, 0.018) * 0.3
        elif key == "membrane":
            # 薄膜:轻而短
            v = math.sin(2 * math.pi * 780 * t) * _env(t, 0.009) * 0.6
            v += math.sin(2 * math.pi * 1500 * t) * _env(t, 0.005) * 0.25
            v += noise * _env(t, 0.004) * 0.35
        elif key == "wood":
            # 木鱼:空灵共鸣
            v = math.sin(2 * math.pi * 520 * t) * _env(t, 0.045) * 0.85
            v += math.sin(2 * math.pi * 1040 * t) * _env(t, 0.024) * 0.35
            v += math.sin(2 * math.pi * 1560 * t) * _env(t, 0.015) * 0.15
            v += noise * _env(t, 0.003) * 0.18
        else:
            v = 0.0
        # 尾部淡出,避免爆音
        fade = min(1.0, (n - i) / (SAMPLE_RATE * 0.006))
        out.append(max(-1.0, min(1.0, v * 0.8 * fade)))
    peak = max(1e-6, max(abs(x) for x in out))
    return dur, [x / peak * 0.85 for x in out]


def ensure_sound_file(key: str) -> str:
    """生成(或复用)指定音色的 WAV 文件并返回路径。"""
    folder = os.path.join(data_root(), "sounds")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"typing_{key}.wav")
    if os.path.exists(path) and os.path.getsize(path) > 44:
        return path
    _dur, samples = _synth(key)
    tmp = path + ".tmp"
    with wave.open(tmp, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(b"".join(struct.pack("<h", int(s * 32767)) for s in samples))
    os.replace(tmp, path)
    return path


class TypingSoundPlayer:
    """轻量播放器:按当前音色循环使用多个 QSoundEffect 实例,支持快速连续击键。"""

    POOL = 4

    def __init__(self):
        self.key = "off"
        self._effects = []
        self._pending = set()
        self._idx = 0
        self._failed = False

    def set_sound(self, key: str):
        self.key = key if key in SOUND_LABELS else "off"
        for fx in self._effects:
            try:
                fx.stop()
            except Exception:
                pass
        self._effects = []
        self._pending = set()
        self._idx = 0
        self._failed = False

    def _ensure_effects(self):
        if self._failed or self.key == "off":
            return False
        if self._effects:
            return True
        try:
            from PySide6.QtCore import QUrl
            from PySide6.QtMultimedia import QSoundEffect
            path = ensure_sound_file(self.key)
            url = QUrl.fromLocalFile(path)
            for _ in range(self.POOL):
                fx = QSoundEffect()
                fx.setSource(url)
                fx.setVolume(0.45)
                try:
                    fx.loadedChanged.connect(lambda loaded, f=fx: self._on_loaded(f, loaded))
                except Exception:
                    pass
                self._effects.append(fx)
            return True
        except Exception:
            self._failed = True
            self._effects = []
            return False

    def _on_loaded(self, fx, loaded: bool):
        if not loaded or self.key == "off" or fx not in self._pending:
            return
        self._pending.discard(fx)
        try:
            fx.play()
        except Exception:
            pass

    def play(self):
        if self.key == "off" or not self._ensure_effects():
            return
        fx = self._effects[self._idx % len(self._effects)]
        self._idx += 1
        try:
            if fx.isLoaded():
                fx.play()
            else:
                # 首次加载为异步;加载完成后自动补播,保证选择/敲击立刻有效
                self._pending.add(fx)
        except Exception:
            pass
