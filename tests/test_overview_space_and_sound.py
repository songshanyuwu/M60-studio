# -*- coding: utf-8 -*-
"""布局总览选中空格字符显示 + 偏好设置切换敲击音效立即生效回归测试。"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from m60studio.core import layers as layers_mod
from m60studio.core.link import DeviceLink
from m60studio.core.sounds import SOUND_KEYS, TYPING_SOUNDS
from m60studio.keyboard_layout import KEYMAP
from m60studio.pages.overview_page import StackedLayersWidget


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _isolated_data(tmp_path, monkeypatch):
    monkeypatch.setenv("M60STUDIO_DATA_DIR", str(tmp_path))


def test_selected_space_label_visible_on_every_layer():
    space = KEYMAP["Space"]
    for layer in range(5):
        labels = layers_mod.layer_labels(layer)
        active = layers_mod.layer_active_codes(layer)
        # 选中时:即使该层空格透明,也要回退显示键帽主刻字/Space,保证字符不被橙色条遮住
        text = StackedLayersWidget._display_label(space, labels, active, selected=True)
        assert text == "Space"
        # 未选中时透明层保持不显示(不干扰当前层布局)
        if "Space" not in active:
            assert StackedLayersWidget._display_label(space, labels, active, selected=False) == ""
        else:
            assert StackedLayersWidget._display_label(space, labels, active, selected=False) == "Space"


def test_selected_transparent_key_falls_back_to_key_legend():
    key = KEYMAP["KeyA"]
    labels = layers_mod.layer_labels(4)
    active = layers_mod.layer_active_codes(4)
    assert StackedLayersWidget._display_label(key, labels, active, selected=True) == key.main
    assert StackedLayersWidget._display_label(key, labels, active, selected=False) == ""
    # 失效/透明标记不应作为文字显示
    assert StackedLayersWidget._display_label(
        key, {"KeyA": "___"}, set(), selected=False) == ""


class FakeSoundPlayer:
    def __init__(self):
        self.key = "off"
        self.events = []

    def set_sound(self, key):
        self.key = key
        self.events.append(("set", key))

    def play(self):
        self.events.append(("play", self.key))


def test_prefs_typing_sound_takes_effect_immediately(qapp, monkeypatch):
    monkeypatch.setattr(DeviceLink, "start", lambda self: None)
    monkeypatch.setattr(DeviceLink, "stop", lambda self: None)
    from m60studio.mainwindow import MainWindow

    win = MainWindow()
    win.show()
    QTest.qWait(40)
    try:
        player = FakeSoundPlayer()
        win.stats_page._typing_sound = player
        combo = win.prefs_page._typing_combo
        # 四种音效逐一在偏好设置中切换(默认初始为青轴,每次切到不同选项触发变更):
        # 立即设置到播放器、试听一次、同步回统计页下拉框
        for key in ("red", "membrane", "wood", "blue"):
            player.events.clear()
            idx = combo.findData(key)
            assert idx >= 0
            combo.setCurrentIndex(idx)
            QTest.qWait(10)
            assert player.key == key
            assert ("set", key) in player.events
            assert ("play", key) in player.events
            assert win.stats_page._sound_combo.currentData() == key
            assert win.stats_page.settings.get("typing_sound") == key
            # 仍在偏好设置页时敲击键盘,统计页音效已立即使用新音色
            player.events.clear()
            win.stats_page.handle_key("KeyA", source="device")
            QTest.qWait(5)
            assert ("play", key) in player.events

        # 选择关闭:立即静音并停止试听,后续敲击不再播放
        player.events.clear()
        off_idx = combo.findData("off")
        assert off_idx >= 0
        combo.setCurrentIndex(off_idx)
        QTest.qWait(10)
        assert player.key == "off"
        assert ("set", "off") in player.events
        assert not any(e[0] == "play" for e in player.events)
        assert win.stats_page._sound_combo.currentData() == "off"
        player.events.clear()
        win.stats_page.handle_key("KeyB", source="device")
        QTest.qWait(5)
        assert player.events == []

        # 再切回木鱼同样立刻生效
        player.events.clear()
        combo.setCurrentIndex(combo.findData("wood"))
        QTest.qWait(10)
        assert player.key == "wood"
        assert ("play", "wood") in player.events

        # 在统计页修改音效后,切到偏好设置应显示最新选项
        win.stats_page._sound_combo.setCurrentIndex(
            win.stats_page._sound_combo.findData("red"))
        QTest.qWait(10)
        assert win.stats_page.settings.get("typing_sound") == "red"
        win.show_page("prefs")
        QTest.qWait(20)
        assert win.prefs_page._typing_combo.currentData() == "red"
    finally:
        win.stats_page.shutdown()
        win.close()
        QTest.qWait(10)


def test_all_sound_options_registered():
    assert SOUND_KEYS == ["off", "blue", "red", "membrane", "wood"]
    assert len(TYPING_SOUNDS) == 5
