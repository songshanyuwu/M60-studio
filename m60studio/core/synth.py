# -*- coding: utf-8 -*-
"""内置复音合成器:让和弦键盘无需外部音源即可发声(QtMultimedia QAudioSink)。"""
from __future__ import annotations

import math
import threading

from PySide6.QtCore import QObject, QTimer
from PySide6.QtMultimedia import QAudioFormat, QAudioSink, QMediaDevices

try:
    import numpy as np
except Exception:  # noqa: BLE001
    np = None

SAMPLE_RATE = 44100
CHANNELS = 2
CHUNK_SECONDS = 0.02
BUFFER_SECONDS = 0.08
ATTACK_STEP = 1.0 / (0.008 * SAMPLE_RATE)
DECAY_STEP = (1.0 - 0.72) / (0.12 * SAMPLE_RATE)
SUSTAIN = 0.72
RELEASE_STEP = 1.0 / (0.35 * SAMPLE_RATE)


class SynthEngine(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._lock = threading.Lock()
        self._voices = {}
        self._master = 0.8
        self._sink = None
        self._io = None
        self._available = False
        self._device_name = ""
        self._timer = QTimer(self)
        self._timer.setInterval(int(CHUNK_SECONDS * 1000))
        self._timer.timeout.connect(self._pump)
        self._init_audio()

    def _init_audio(self):
        if np is None:
            return
        try:
            device = QMediaDevices.defaultAudioOutput()
            if device is None:
                return
            fmt = QAudioFormat()
            fmt.setSampleRate(SAMPLE_RATE)
            fmt.setChannelCount(CHANNELS)
            fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
            if not device.isFormatSupported(fmt):
                return
            self._sink = QAudioSink(device, fmt, self)
            self._sink.setBufferSize(int(SAMPLE_RATE * CHANNELS * 2 * BUFFER_SECONDS))
            self._io = self._sink.start()
            if self._io is not None:
                self._available = True
                self._device_name = device.description()
                self._timer.start()
        except Exception:  # noqa: BLE001
            self._available = False

    def is_available(self) -> bool:
        return self._available

    def device_name(self) -> str:
        return self._device_name

    def set_master(self, value: float):
        self._master = max(0.0, min(1.0, float(value)))

    def note_on(self, note: int, velocity: int = 100):
        if not self._available:
            return
        freq = 440.0 * (2.0 ** ((note - 69) / 12.0))
        amp = max(0.05, min(1.0, velocity / 127.0)) * 0.22
        with self._lock:
            self._voices[int(note)] = {
                "phase": 0.0,
                "freq": freq,
                "amp": amp,
                "env": 0.0,
                "state": "attack",
            }

    def note_off(self, note: int):
        with self._lock:
            voice = self._voices.get(int(note))
            if voice is not None and voice["state"] != "release":
                voice["state"] = "release"

    def all_notes_off(self):
        with self._lock:
            self._voices.clear()

    def _pump(self):
        if not self._available or self._io is None:
            return
        try:
            if self._sink.bytesFree() < 2048:
                return
            data = self._render(int(SAMPLE_RATE * CHUNK_SECONDS))
            if data:
                self._io.write(data)
        except Exception:  # noqa: BLE001
            pass

    def _render(self, frames: int) -> bytes:
        with self._lock:
            if not self._voices:
                return b""
            steps = np.arange(1, frames + 1, dtype=np.float64)
            mix = np.zeros(frames, dtype=np.float64)
            dead = []
            for note, voice in self._voices.items():
                phase = voice["phase"] + 2.0 * math.pi * voice["freq"] * steps / SAMPLE_RATE
                wave = np.sin(phase) + 0.35 * np.sin(2.0 * phase) + 0.15 * np.sin(3.0 * phase)
                state = voice["state"]
                env0 = voice["env"]
                if state == "attack":
                    env = np.minimum(1.0, env0 + ATTACK_STEP * steps)
                    env_end = float(env[-1])
                    if env_end >= 1.0:
                        voice["state"] = "decay"
                elif state == "decay":
                    env = np.maximum(SUSTAIN, env0 - DECAY_STEP * steps)
                    env_end = float(env[-1])
                    if env_end <= SUSTAIN:
                        voice["state"] = "sustain"
                elif state == "sustain":
                    env = np.full(frames, SUSTAIN, dtype=np.float64)
                    env_end = SUSTAIN
                else:
                    env = np.maximum(0.0, env0 - RELEASE_STEP * steps)
                    env_end = float(env[-1])
                    if env_end <= 0.0:
                        dead.append(note)
                voice["env"] = env_end
                voice["phase"] = (voice["phase"] + 2.0 * math.pi * voice["freq"] * frames / SAMPLE_RATE) % (2.0 * math.pi)
                mix += wave * env * voice["amp"]
            for note in dead:
                self._voices.pop(note, None)
        mix = np.tanh(mix * self._master)
        pcm = (np.clip(mix, -1.0, 1.0) * 32767.0).astype(np.int16)
        stereo = np.repeat(pcm, CHANNELS)
        return stereo.tobytes()

    def shutdown(self):
        self._timer.stop()
        self.all_notes_off()
        if self._sink is not None:
            try:
                self._sink.stop()
            except Exception:  # noqa: BLE001
                pass
            self._sink = None
            self._io = None
        self._available = False
