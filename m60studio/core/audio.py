# -*- coding: utf-8 -*-
"""音频律动输入:通过 QtMultimedia 捕获输入设备(麦克风 / BlackHole 等环回设备),
计算 RMS 电平与低/高频段能量,供灯光页做实时律动。"""
from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices

try:
    import numpy as np
except Exception:  # pragma: no cover - numpy 缺失时退化为无音频律动
    np = None

SAMPLE_RATE = 16000
CHUNK_BYTES = 1024
LOOPBACK_HINTS = ("blackhole", "loopback", "soundflower", "aggregate", "virtual", "ideshare")


def _device_id(device) -> str:
    try:
        return bytes(device.id()).decode("utf-8", "replace")
    except Exception:
        return ""


def list_inputs() -> list:
    """返回可用音频输入设备列表:[{id, name, default, loopback}]。"""
    out = []
    try:
        default_id = _device_id(QMediaDevices.defaultAudioInput())
        for d in QMediaDevices.audioInputs():
            did = _device_id(d)
            name = d.description()
            hay = (name + " " + did).lower()
            out.append({
                "id": did,
                "name": name,
                "default": did == default_id or bool(d.isDefault()),
                "loopback": any(k in hay for k in LOOPBACK_HINTS),
            })
    except Exception:
        pass
    return out


def preferred_input(inputs=None) -> str:
    """优先选择环回设备(BlackHole / IdeaShare 等),否则默认输入。"""
    inputs = inputs if inputs is not None else list_inputs()
    for item in inputs:
        if item.get("loopback"):
            return item["id"]
    for item in inputs:
        if item.get("default"):
            return item["id"]
    return inputs[0]["id"] if inputs else ""


class AudioReactive(QObject):
    level_changed = Signal(float, float, float)  # 总电平, 低频, 高频 (0..1)
    error = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._source = None
        self._io = None
        self._device = None
        self._active = False
        self._buffer = bytearray()
        self._level = 0.0
        self._low = 0.0
        self._high = 0.0

    def is_active(self) -> bool:
        return self._active

    def device_name(self) -> str:
        try:
            return self._device.description() if self._device is not None else ""
        except Exception:
            return ""

    def start(self, device_id: str = None) -> bool:
        self.stop()
        if np is None:
            self.error.emit("缺少 numpy，无法启用音频律动")
            return False
        try:
            devices = QMediaDevices.audioInputs()
            if not devices:
                self.error.emit("未检测到音频输入设备")
                return False
            device = None
            if device_id:
                for d in devices:
                    if _device_id(d) == device_id:
                        device = d
                        break
            if device is None:
                device = QMediaDevices.defaultAudioInput() or devices[0]
            fmt = QAudioFormat()
            fmt.setSampleRate(SAMPLE_RATE)
            fmt.setChannelCount(1)
            fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
            if not device.isFormatSupported(fmt):
                fmt = device.preferredFormat()
                if fmt.sampleFormat() != QAudioFormat.SampleFormat.Int16:
                    self.error.emit("音频设备不支持 16-bit PCM")
                    return False
            source = QAudioSource(device, fmt)
            try:
                source.setBufferSize(8192)
            except Exception:
                pass
            io = source.start()
            if io is None:
                self.error.emit("无法启动音频捕获")
                return False
            self._source = source
            self._io = io
            self._device = device
            self._active = True
            self._buffer.clear()
            io.readyRead.connect(self._read)
            return True
        except Exception as exc:  # noqa: BLE001 - 音频后端错误统一回报界面
            self.error.emit(str(exc))
            self.stop()
            return False

    def stop(self):
        self._active = False
        if self._source is not None:
            try:
                self._source.stop()
            except Exception:
                pass
            try:
                self._source.deleteLater()
            except Exception:
                pass
        self._source = None
        self._io = None
        self._device = None
        self._buffer.clear()

    def _read(self):
        if self._io is None:
            return
        try:
            data = bytes(self._io.readAll())
        except Exception:
            return
        if not data:
            return
        self._buffer.extend(data)
        while len(self._buffer) >= CHUNK_BYTES:
            chunk = bytes(self._buffer[:CHUNK_BYTES])
            del self._buffer[:CHUNK_BYTES]
            self._process(chunk)

    def _process(self, chunk: bytes):
        if np is None or not chunk:
            return
        try:
            samples = np.frombuffer(chunk, dtype=np.int16).astype(np.float32) / 32768.0
        except Exception:
            return
        if samples.size == 0:
            return
        rms = float(np.sqrt(np.mean(samples * samples)))
        level = max(0.0, min(1.0, rms * 7.0))
        low = high = 0.0
        try:
            window = np.hanning(samples.size)
            spec = np.abs(np.fft.rfft(samples * window))
            freqs = np.fft.rfftfreq(samples.size, 1.0 / float(SAMPLE_RATE))
            low_mask = (freqs >= 40.0) & (freqs < 250.0)
            high_mask = (freqs >= 2000.0) & (freqs < 8000.0)
            if np.any(low_mask):
                low = max(0.0, min(1.0, float(np.mean(spec[low_mask])) / 18.0))
            if np.any(high_mask):
                high = max(0.0, min(1.0, float(np.mean(spec[high_mask])) / 12.0))
        except Exception:
            pass
        self._level = self._level * 0.55 + level * 0.45
        self._low = self._low * 0.6 + low * 0.4
        self._high = self._high * 0.6 + high * 0.4
        self.level_changed.emit(self._level, self._low, self._high)
