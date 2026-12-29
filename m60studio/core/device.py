# -*- coding: utf-8 -*-
"""设备发现:CIRCUITPY 挂载检测 + 串口枚举 + 固件版本读取。"""
from __future__ import annotations

import glob
import os
import re
from dataclasses import dataclass

MOUNT = "/Volumes/CIRCUITPY"
VID = 0x2886
PID = 0xF002


@dataclass
class DeviceInfo:
    connected: bool = False
    mount: str = MOUNT
    firmware: str = ""
    port: str = ""
    transport: str = ""


def _read_firmware(mount: str) -> str:
    path = os.path.join(mount, "boot_out.txt")
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            first = f.readline().strip()
    except OSError:
        return ""
    m = re.search(r"CircuitPython\s+(\d+\.\d+\.\d+(?:-[A-Za-z]+\.?\d*)?)", first)
    return m.group(1) if m else first


def _find_port() -> str:
    try:
        from serial.tools import list_ports  # type: ignore

        for p in list_ports.comports():
            if p.vid == VID and p.pid == PID:
                return p.device
    except Exception:
        pass
    for pattern in ("/dev/cu.usbmodem*", "/dev/tty.usbmodem*"):
        found = sorted(glob.glob(pattern))
        if found:
            return found[0]
    return ""


def detect() -> DeviceInfo:
    info = DeviceInfo(mount=MOUNT)
    if os.path.isdir(MOUNT) and os.path.isfile(os.path.join(MOUNT, "code.py")):
        info.connected = True
        info.firmware = _read_firmware(MOUNT)
        info.port = _find_port()
        info.transport = "USB-C"
    return info


def pull_heatmap(port: str = None) -> dict:
    """经串口 raw REPL 读取 NVM 热力图,返回 {'ble_id', 'counts'}。"""
    from .protocol import ProtocolError, ReplClient
    from .stats import decode_nvm

    info = detect()
    port = port or info.port
    if not port:
        if not info.connected:
            raise ProtocolError("未检测到 M60 键盘")
        raise ProtocolError("未找到 M60 串口")
    client = ReplClient(port)
    client.open()
    try:
        raw = client.read_nvm()
    finally:
        client.close()
    return decode_nvm(raw)
