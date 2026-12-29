# -*- coding: utf-8 -*-
"""串口 REPL 协议封装:通过 CircuitPython raw REPL 读取 NVM 热力图。

流程:Ctrl-C ×2 进入 REPL → Ctrl-A 进入 raw REPL → 发送代码 + Ctrl-D 执行
→ 读取 OK<out>\\x04<err>\\x04> → Ctrl-B 退出 raw → Ctrl-D 软重载 code.py。
"""
from __future__ import annotations

import os
import re
import select
import termios
import time
import tty


class ProtocolError(Exception):
    pass


class ReplClient:
    def __init__(self, port: str, baudrate: int = 115200, timeout: float = 3.0):
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self._fd = None

    def open(self):
        fd = os.open(self.port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        try:
            tty.setraw(fd)
            attrs = termios.tcgetattr(fd)
            attrs[4] = attrs[5] = self.baudrate
            termios.tcsetattr(fd, termios.TCSANOW, attrs)
        except Exception:
            os.close(fd)
            raise
        self._fd = fd

    def close(self):
        if self._fd is not None:
            try:
                os.close(self._fd)
            finally:
                self._fd = None

    def _write(self, data: bytes):
        view = memoryview(data)
        while view:
            try:
                written = os.write(self._fd, view)
            except BlockingIOError:
                select.select([], [self._fd], [], 0.05)
                continue
            if written <= 0:
                break
            view = view[written:]

    def _read(self, seconds: float) -> bytes:
        out = b""
        end = time.time() + seconds
        while time.time() < end:
            r, _, _ = select.select([self._fd], [], [], 0.05)
            if r:
                try:
                    chunk = os.read(self._fd, 4096)
                except BlockingIOError:
                    continue
                if chunk:
                    out += chunk
        return out

    def _wait_for(self, tokens, timeout: float) -> bytes:
        buf = b""
        end = time.time() + timeout
        while time.time() < end:
            r, _, _ = select.select([self._fd], [], [], 0.05)
            if r:
                try:
                    chunk = os.read(self._fd, 4096)
                except BlockingIOError:
                    continue
                buf += chunk
                if any(t in buf for t in tokens):
                    return buf
        return buf

    def _enter_raw(self):
        self._read(0.15)
        self._write(b"\x03")
        time.sleep(0.25)
        self._write(b"\x03")
        buf = self._wait_for([b">>> "], 3.0)
        if b">>> " not in buf:
            raise ProtocolError("未能进入 REPL 提示符")
        self._write(b"\x01")
        buf = self._wait_for([b"raw REPL"], 2.0)
        if b"raw REPL" not in buf:
            raise ProtocolError("未能进入 raw REPL")

    def _leave_raw(self):
        try:
            self._write(b"\x02")
            time.sleep(0.15)
            self._write(b"\x04")
            time.sleep(0.2)
            self._read(0.4)
        except OSError:
            pass

    def exec_code(self, code: str, timeout: float = None) -> str:
        """在 raw REPL 中执行代码,返回 stdout 文本;出错抛 ProtocolError。"""
        timeout = timeout or self.timeout
        self._enter_raw()
        try:
            payload = code.replace("\r\n", "\n").encode("utf-8")
            self._write(payload + b"\r\n\x04")
            buf = b""
            end = time.time() + timeout
            while time.time() < end:
                r, _, _ = select.select([self._fd], [], [], 0.05)
                if r:
                    try:
                        chunk = os.read(self._fd, 4096)
                    except BlockingIOError:
                        continue
                    buf += chunk
                    if buf.count(b"\x04") >= 2:
                        break
            parts = buf.split(b"\x04")
            if len(parts) < 2:
                raise ProtocolError("执行超时")
            if not parts[0].startswith(b"OK"):
                raise ProtocolError("执行失败: %s" % parts[0][:120].decode("utf-8", "replace"))
            err = parts[1].strip()
            if err:
                raise ProtocolError("设备报错: %s" % err.decode("utf-8", "replace").strip())
            return parts[0][2:].decode("utf-8", "replace")
        finally:
            self._leave_raw()

    def read_nvm(self) -> bytes:
        """读取 M60 的 272 字节 NVM(4 个头部 uint32 + 64 个热力图计数)。"""
        out = self.exec_code(
            "import microcontroller, binascii\n"
            "print(binascii.hexlify(microcontroller.nvm[:272]))"
        )
        m = re.search(r"([0-9a-fA-F]{544})", out)
        if not m:
            raise ProtocolError("NVM 返回格式异常: %r" % out[:80])
        return bytes.fromhex(m.group(1))
