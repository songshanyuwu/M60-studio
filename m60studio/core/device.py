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


def find_ports() -> list[str]:
    """返回可能连接 M60 的串口候选列表(有序、去重)。

    优先 pyserial 识别出的 M60 VID/PID,其次 /dev/cu.usbmodem*。
    外接 USB 键盘/串口设备也可能出现在 usbmodem 列表里,调用方必须用
    PING/PONG 握手确认目标,不能仅凭端口打开成功就认为已连接。
    """
    ports: list[str] = []

    def add(device: str):
        if device and device not in ports:
            ports.append(device)

    try:
        from serial.tools import list_ports  # type: ignore

        for p in list_ports.comports():
            if p.vid == VID and p.pid == PID:
                add(p.device)
    except Exception:
        pass
    for pattern in ("/dev/cu.usbmodem*",):
        for port in sorted(glob.glob(pattern)):
            add(port)
    if not ports:
        for pattern in ("/dev/tty.usbmodem*",):
            for port in sorted(glob.glob(pattern)):
                add(port)
    return ports


def _find_port() -> str:
    ports = find_ports()
    return ports[0] if ports else ""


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
