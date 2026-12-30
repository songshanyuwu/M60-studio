# -*- coding: utf-8 -*-
"""新增交互/数据特性的回归测试:热力图时间范围、演示数据判定、音效文件、键帽标记与图层数据。"""
import json
import os
import wave

from m60studio.core import layers as layers_mod
from m60studio.core.sounds import TYPING_SOUNDS, ensure_sound_file
from m60studio.core.stats import StatsStore
from m60studio.keyboard_layout import ALL_KEYS, FUNCTION_MARKS, KEYMAP


def test_heat_synced_at_and_range_metadata(tmp_path):
    store = StatsStore(str(tmp_path))
    store.set_heat({"KeyA": 3, "KeyB": 2}, "nvm", "2026-12-30")
    day = store.load_day("2026-12-30")
    assert day["heat_source"] == "nvm"
    assert len(day["heat_synced_at"]) >= 10  # YYYY-MM-DD HH:MM
    agg = store.aggregate(__import__("datetime").date(2026, 12, 30), __import__("datetime").date(2026, 12, 30))
    assert agg["heat_source"] == "nvm"
    assert agg["heat_synced_at"] == day["heat_synced_at"]


def test_has_any_data_detects_records_across_days(tmp_path):
    store = StatsStore(str(tmp_path))
    assert store.has_any_data() is False
    store.record_key("KeyE", "2026-12-29")
    store.flush()
    fresh = StatsStore(str(tmp_path))
    assert fresh.has_any_data() is True


def test_typing_sound_presets_generate_valid_wav(tmp_path, monkeypatch):
    monkeypatch.setenv("M60STUDIO_DATA_DIR", str(tmp_path))
    keys = [k for k, _ in TYPING_SOUNDS if k != "off"]
    assert len(keys) >= 4
    for key in keys:
        path = ensure_sound_file(key)
        assert os.path.exists(path)
        with wave.open(path, "rb") as w:
            assert w.getnchannels() == 1
            assert w.getframerate() == 44100
            assert 0.03 <= w.getnframes() / 44100.0 <= 0.2


def test_function_markers_cover_new_shortcuts():
    assert KEYMAP["KeyD"].marks == ("L2",)
    assert KEYMAP["KeyB"].marks == ("L3",)
    assert KEYMAP["ShiftRight"].marks == ("L4",)
    assert KEYMAP["BracketLeft"].marks == ("Vol-",)
    assert KEYMAP["AltRight"].nav == "←"
    assert KEYMAP["ControlRight"].nav == "→"
    for code in FUNCTION_MARKS:
        assert code in KEYMAP, "marker key missing from layout: %s" % code


def test_layers_json_matches_firmware_layer3_and_shift():
    root = os.path.dirname(os.path.dirname(__file__))
    with open(os.path.join(root, "m60studio", "layers.json"), "r", encoding="utf-8") as f:
        data = json.load(f)
    l0, l3 = data["layers"][0], data["layers"][3]
    assert len(l0) == 61 and len(l3) == 61
    # Q(15)=RGB_MOD, I(22)=USB, Caps(28)=RGB toggle; Tab(14)/U(21) 透明
    assert l3[15] == "RGB+"
    assert l3[22] == "USB"
    assert l3[28] == "RGB"
    assert l3[14] == "___" and l3[21] == "___"
    # 左右 Shift 都进入 L4
    assert l0[41] == "L4+Shift" and l0[52] == "L4+Shift"
    # 键位索引与 keyboard_layout 顺序一致
    active = layers_mod.layer_active_codes(3)
    assert "KeyQ" in active or KEYMAP["KeyQ"].code in active
