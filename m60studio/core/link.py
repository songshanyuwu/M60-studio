# -*- coding: utf-8 -*-
"""与 M60 固件的串口长连接:灯效指令下发 + 实时按键事件 + 热力图读取。

固件侧见 M60-Keyboard/firmware-config/m60studio.py。
"""
from __future__ import annotations

import os
import select
import termios
import threading
import time
import tty

from PySide6.QtCore import QObject, Signal

from .stats import decode_nvm


class DeviceLink(QObject):
    connected_changed = Signal(bool)
    key_event = Signal(int, int)      # 矩阵索引, 是否按下
    heat_received = Signal(dict)      # {'ble_id', 'counts'}
    light_state = Signal(dict)        # {'mode','enabled','hue','sat','val'}
    line_received = Signal(str)
    error = Signal(str)

    def __init__(self, port: str = None, parent=None):
        super().__init__(parent)
        self._port = port
        self._fd = None
        self._lock = threading.Lock()
        self._running = False
        self._thread = None
        self._connected = False

    def is_connected(self) -> bool:
        return self._connected

    def start(self):
        if self._thread is not None and self._thread.is_alive():
            return
        self._running = True
        self._thread = threading.Thread(target=self._run, name="m60-link", daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=1.5)
            self._thread = None
        self._close()
        self._set_connected(False)

    # ---------- 串口 ----------
    def _open(self) -> bool:
        port = self._port
        if not port:
            from .device import detect

            port = detect().port
        if not port:
            return False
        try:
            fd = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
            tty.setraw(fd)
            attrs = termios.tcgetattr(fd)
            attrs[4] = attrs[5] = 115200
            termios.tcsetattr(fd, termios.TCSANOW, attrs)
        except OSError:
            return False
        with self._lock:
            self._fd = fd
        self._port = port
        return True

    def _close(self):
        with self._lock:
            if self._fd is not None:
                try:
                    os.close(self._fd)
                except OSError:
                    pass
                self._fd = None

    def _set_connected(self, value: bool):
        if value != self._connected:
            self._connected = value
            self.connected_changed.emit(value)

    def _run(self):
        buf = b""
        while self._running:
            if self._fd is None:
                if not self._open():
                    self._set_connected(False)
                    time.sleep(1.0)
                    continue
                buf = b""
                self._set_connected(True)
                self.send("PING")
                self.send("L state")
            try:
                r, _, _ = select.select([self._fd], [], [], 0.05)
            except (OSError, ValueError):
                self._close()
                self._set_connected(False)
                continue
            if not r:
                continue
            try:
                chunk = os.read(self._fd, 4096)
            except BlockingIOError:
                continue
            except OSError:
                self._close()
                self._set_connected(False)
                continue
            if not chunk:
                continue
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                self._handle_line(line.strip().decode("utf-8", "replace"))

    def _handle_line(self, line: str):
        if not line:
            return
        if line.startswith("K "):
            parts = line.split()
            if len(parts) >= 3:
                try:
                    self.key_event.emit(int(parts[1]), int(parts[2]))
                except ValueError:
                    pass
            return
        if line.startswith("HEAT "):
            try:
                raw = bytes.fromhex(line[5:].strip())
                self.heat_received.emit(decode_nvm(raw))
            except Exception as exc:  # noqa: BLE001
                self.error.emit("热力图解析失败: %s" % exc)
            return
        if line.startswith("STATE "):
            parts = line.split()
            if len(parts) >= 6:
                try:
                    self.light_state.emit({
                        "mode": int(parts[1]),
                        "enabled": bool(int(parts[2])),
                        "hue": int(parts[3]),
                        "sat": int(parts[4]),
                        "val": int(parts[5]),
                    })
                except ValueError:
                    pass
            return
        self.line_received.emit(line)

    # ---------- 指令 ----------
    def send(self, command: str) -> bool:
        data = (command + "\n").encode("utf-8")
        with self._lock:
            if self._fd is None:
                return False
            try:
                view = memoryview(data)
                while view:
                    try:
                        written = os.write(self._fd, view)
                    except BlockingIOError:
                        select.select([], [self._fd], [], 0.05)
                        continue
                    if written <= 0:
                        return False
                    view = view[written:]
                return True
            except OSError:
                return False

    def request_heat(self) -> bool:
        return self.send("HEAT")

    def request_state(self) -> bool:
        return self.send("L state")

    def set_mode(self, mode: int) -> bool:
        return self.send("L mode %d" % int(mode))

    def set_brightness(self, val: int) -> bool:
        return self.send("L bright %d" % max(1, min(255, int(val))))

    def set_hue(self, hue: int) -> bool:
        return self.send("L hue %d" % (int(hue) & 0xFF))

    def set_sat(self, sat: int) -> bool:
        return self.send("L sat %d" % max(0, min(255, int(sat))))

    def set_val(self, val: int) -> bool:
        return self.send("L val %d" % max(1, min(255, int(val))))

    def toggle(self) -> bool:
        return self.send("L toggle")

    def next_mode(self) -> bool:
        return self.send("L next")
