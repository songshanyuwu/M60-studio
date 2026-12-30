# -*- coding: utf-8 -*-
"""灯效同步回归测试:单设备/多设备、前后台切换、失败与超时反馈。"""
import os
import pty
import threading
import time
import tty

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QObject, Signal
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from m60studio.core import device as device_mod
from m60studio.core.link import DeviceLink
from m60studio.pages.light_page import LightPage


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    return app


def wait_until(predicate, timeout=2.5, step=0.01):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        QApplication.processEvents()
        if predicate():
            return True
        QTest.qWait(int(step * 1000))
    return bool(predicate())


class FakeLink(QObject):
    connected_changed = Signal(bool)
    key_event = Signal(int, int)
    heat_received = Signal(dict)
    light_state = Signal(dict)
    line_received = Signal(str)
    error = Signal(str)

    def __init__(self, connected=True):
        super().__init__()
        self._connected = connected
        self.commands = []
        self.fail = set()

    def is_connected(self):
        return self._connected

    def set_connected(self, value):
        self._connected = bool(value)
        self.connected_changed.emit(self._connected)

    def _record(self, kind, value):
        self.commands.append((kind, value))
        return kind not in self.fail

    def request_state(self):
        return self._record("state", None)

    def set_mode(self, mode):
        return self._record("mode", int(mode))

    def set_brightness(self, val):
        return self._record("bright", int(val))

    def set_hue(self, hue):
        return self._record("hue", int(hue))

    def set_sat(self, sat):
        return self._record("sat", int(sat))


def make_page(link):
    page = LightPage()
    page.set_link(link)
    if hasattr(link, "commands"):
        link.commands.clear()
    page._preview_label.setText("")
    return page


def set_demo_values(page):
    page._on_mode_clicked(7)
    page._on_brightness(80)
    page._on_hue(180)
    page._on_sat(50)


def expected_state(page):
    return {
        "mode": page._mode,
        "enabled": True,
        "hue": page._hue,
        "sat": page._sat,
        "val": page._val,
    }


def click_sync(page):
    QTest.mouseClick(page._sync_btn, __import__("PySide6.QtCore", fromlist=["Qt"]).Qt.MouseButton.LeftButton)


def test_sync_single_device_success_and_latency(qapp):
    link = FakeLink(True)
    page = make_page(link)
    set_demo_values(page)
    link.commands.clear()
    click_sync(page)
    assert [c[0] for c in link.commands] == ["mode", "bright", "hue", "sat", "state"]
    assert page._sync_btn.isEnabled() is False
    assert page._sync_pending is not None
    assert "正在同步" in page._preview_label.text()
    state = expected_state(page)
    QTest.qWait(10)
    link.light_state.emit(state)
    QTest.qWait(5)
    text = page._preview_label.text()
    assert text.startswith("已同步到键盘 ✓")
    assert "中心扩散" in text and "亮度 80%" in text and "色相 18" in text and "饱和 50%" in text
    assert page._sync_pending is None
    assert page._sync_btn.isEnabled() is True
    assert page._last_sync_ms is not None and 0 <= page._last_sync_ms < 500


def test_sync_disconnected_is_reported_without_writes(qapp):
    link = FakeLink(False)
    page = make_page(link)
    click_sync(page)
    assert "键盘未连接" in page._preview_label.text()
    assert link.commands == []
    assert page._sync_btn.isEnabled() is True


def test_sync_write_failure_reports_error(qapp):
    link = FakeLink(True)
    page = make_page(link)
    link.fail.add("hue")
    click_sync(page)
    assert "同步失败" in page._preview_label.text()
    assert page._sync_pending is None
    assert page._sync_btn.isEnabled() is True


def test_sync_ignores_stale_state_until_matching(qapp):
    link = FakeLink(True)
    page = make_page(link)
    set_demo_values(page)
    want = expected_state(page)
    click_sync(page)
    stale = dict(want, mode=1, hue=0, sat=255, val=255)
    link.light_state.emit(stale)
    QTest.qWait(5)
    assert page._sync_pending is not None
    assert page._mode == want["mode"]
    assert page._hue == want["hue"]
    assert page._sync_btn.isEnabled() is False
    assert "正在同步" in page._preview_label.text()
    link.light_state.emit(want)
    QTest.qWait(5)
    assert page._sync_pending is None
    assert page._preview_label.text().startswith("已同步到键盘 ✓")


def test_sync_timeout_and_err_feedback(qapp):
    link = FakeLink(True)
    page = make_page(link)
    page._sync_timeout_ms = 40
    click_sync(page)
    QTest.qWait(90)
    assert "同步超时" in page._preview_label.text()
    assert page._sync_pending is None
    assert page._sync_btn.isEnabled() is True

    click_sync(page)
    link.line_received.emit("ERR light")
    QTest.qWait(5)
    assert "同步失败" in page._preview_label.text()
    assert page._sync_pending is None


def test_sync_disconnect_midway_reports_interruption(qapp):
    link = FakeLink(True)
    page = make_page(link)
    click_sync(page)
    link.set_connected(False)
    QTest.qWait(5)
    assert "同步中断" in page._preview_label.text()
    assert page._sync_pending is None
    assert page._sync_btn.isEnabled() is True


def test_sync_across_foreground_background_switch(qapp):
    link = FakeLink(True)
    page = make_page(link)
    set_demo_values(page)
    click_sync(page)
    page.on_app_active(False)
    page.on_app_active(True)
    # 同步进行中不应额外请求状态,等待中的同步继续有效
    assert [c[0] for c in link.commands][-1] == "state"
    assert len([c for c in link.commands if c[0] == "state"]) == 1
    link.light_state.emit(expected_state(page))
    QTest.qWait(5)
    assert page._preview_label.text().startswith("已同步到键盘 ✓")
    # 回到前台后重新拉取设备状态
    link.commands.clear()
    page.on_app_active(True)
    assert [c[0] for c in link.commands] == ["state"]
    # 后台切换后再次同步仍能成功
    link.commands.clear()
    click_sync(page)
    link.light_state.emit(expected_state(page))
    QTest.qWait(5)
    assert page._preview_label.text().startswith("已同步到键盘 ✓")


class FakeM60:
    """PTY 上模拟一台串口设备;respond=False 模拟外接键盘/其它串口设备。"""

    def __init__(self, respond=True, mode=7):
        self.respond = respond
        self.mode = mode
        self.enabled = 1
        self.hue = 0
        self.sat = 255
        self.val = 128
        self.master, self.slave = pty.openpty()
        tty.setraw(self.master)
        self.port = os.ttyname(self.slave)
        self.lines = []
        self._stop = False
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _state_line(self):
        return "STATE %d %d %d %d %d" % (
            self.mode, self.enabled, self.hue, self.sat, self.val)

    def _handle(self, text):
        if not self.respond or not text:
            return
        if text == "PING":
            os.write(self.master, b"PONG\n")
        elif text.startswith("L state"):
            os.write(self.master, (self._state_line() + "\n").encode())
        elif text.startswith("L mode "):
            self.mode = int(text.split()[2]) & 0xFF
            self.enabled = 1
            os.write(self.master, b"OK L mode\n")
        elif text.startswith("L bright "):
            self.val = max(1, min(255, int(text.split()[2])))
            self.enabled = 1
            os.write(self.master, b"OK L bright\n")
        elif text.startswith("L hue "):
            self.hue = int(text.split()[2]) & 0xFF
            os.write(self.master, b"OK L hue\n")
        elif text.startswith("L sat "):
            self.sat = max(0, min(255, int(text.split()[2])))
            os.write(self.master, b"OK L sat\n")
        elif text.startswith("L "):
            os.write(self.master, b"OK L\n")

    def _run(self):
        import select as _select
        buf = b""
        while not self._stop:
            try:
                ready, _, _ = _select.select([self.master], [], [], 0.05)
            except (OSError, ValueError):
                break
            if not ready:
                continue
            try:
                chunk = os.read(self.master, 1024)
            except OSError:
                break
            if not chunk:
                break
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                text = line.strip().decode("utf-8", "replace")
                self.lines.append(text)
                try:
                    self._handle(text)
                except OSError:
                    break

    def close(self):
        self._stop = True
        self._thread.join(timeout=0.8)
        try:
            os.close(self.master)
        except OSError:
            pass
        try:
            os.close(self.slave)
        except OSError:
            pass


def test_multi_device_external_serial_ignored_and_sync_hits_m60(qapp, monkeypatch):
    external = FakeM60(respond=False)
    m60 = FakeM60(respond=True)
    try:
        monkeypatch.setattr(device_mod, "find_ports", lambda: [external.port, m60.port])
        link = DeviceLink()
        link._probe_timeout = 0.25
        link.start()
        try:
            assert wait_until(lambda: link.is_connected(), timeout=3.0)
            assert link.connected_port() == m60.port
            assert link.connected_port() != external.port
            page = make_page(link)
            set_demo_values(page)
            m60.lines.clear()
            external.lines.clear()
            click_sync(page)
            want = expected_state(page)
            assert wait_until(lambda: page._preview_label.text().startswith("已同步到键盘 ✓"), timeout=2.0)
            assert page._last_sync_ms is not None and page._last_sync_ms < 800
            # 灯效指令只发给 M60,而不是外接设备
            assert ("L mode %d" % want["mode"]) in m60.lines
            assert ("L bright %d" % want["val"]) in m60.lines
            assert ("L hue %d" % want["hue"]) in m60.lines
            assert ("L sat %d" % want["sat"]) in m60.lines
            assert any(x.startswith("L state") for x in m60.lines)
            assert not any(x.startswith("L ") for x in external.lines)
        finally:
            link.stop()
    finally:
        external.close()
        m60.close()


def test_multi_responsive_devices_targets_bound_device(qapp, monkeypatch):
    first = FakeM60(respond=True, mode=1)
    second = FakeM60(respond=True, mode=7)
    try:
        monkeypatch.setattr(device_mod, "find_ports", lambda: [first.port, second.port])
        link = DeviceLink()
        link._probe_timeout = 0.25
        link.start()
        try:
            assert wait_until(lambda: link.is_connected(), timeout=2.0)
            target = link.connected_port()
            assert target in (first.port, second.port)
            bound, other = (first, second) if target == first.port else (second, first)
            page = make_page(link)
            # 等首个 STATE 同步进 UI
            assert wait_until(lambda: page._mode == (1 if bound is first else 7), timeout=1.5)
            page._on_mode_clicked(7)
            page._on_brightness(60)
            page._on_hue(90)
            page._on_sat(80)
            bound.lines.clear()
            other.lines.clear()
            click_sync(page)
            assert wait_until(lambda: page._preview_label.text().startswith("已同步到键盘 ✓"), timeout=2.0)
            assert ("L mode 7") in bound.lines
            assert not any(x.startswith("L ") for x in other.lines)
        finally:
            link.stop()
    finally:
        first.close()
        second.close()


def test_only_external_serial_never_marks_connected(qapp, monkeypatch):
    external = FakeM60(respond=False)
    try:
        monkeypatch.setattr(device_mod, "find_ports", lambda: [external.port])
        link = DeviceLink()
        link._probe_timeout = 0.15
        link.start()
        try:
            QTest.qWait(700)
            assert link.is_connected() is False
            assert link.connected_port() == ""
        finally:
            link.stop()
    finally:
        external.close()
