# -*- coding: utf-8 -*-
"""打字统计页响应式显示 + 按键时序图无限延伸/滚动回归测试。"""
import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton

from m60studio.core.diagnostics import TimingLane, TimingRow
from m60studio.pages.diagnostics_page import DiagnosticsPage
from m60studio.pages.stats_page import StatsPage
from m60studio.widgets.timing_chart import LANE_HEIGHT, TimingChartPanel


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _isolated_data(tmp_path, monkeypatch):
    monkeypatch.setenv("M60STUDIO_DATA_DIR", str(tmp_path))


def pump(ms=30):
    QTest.qWait(ms)
    QApplication.processEvents()


# ---------------------------------------------------------------- 打字统计页
@pytest.mark.parametrize("width,height,compact", [
    (1146, 862, False),   # 默认窗口 1360x900 的内容区
    (966, 862, True),     # 最小窗口 1180x900 的内容区
    (1226, 862, False),   # 放大窗口 1440x900 的内容区
])
def test_stats_page_all_content_fits_without_clipping(qapp, width, height, compact):
    page = StatsPage()
    page.resize(width, height)
    page.show()
    pump(60)
    scroll = page._scroll
    viewport = scroll.viewport()
    content = scroll.widget()
    assert page._compact is compact
    # 不允许横向截断/溢出:内容最小宽度不超过可视宽度,横向滚动条不出现
    assert content.minimumSizeHint().width() <= viewport.width()
    assert not scroll.horizontalScrollBar().isVisible()
    assert scroll.horizontalScrollBar().maximum() == 0
    # 默认/最小/放大窗口下纵向也不需要滚动,全部元素完整展示
    assert content.minimumSizeHint().height() <= viewport.height()
    assert not scroll.verticalScrollBar().isVisible()
    for card in (page._light_card, page._status_card):
        pos = card.mapTo(viewport, QPoint(0, 0))
        assert pos.x() >= 0
        assert pos.x() + card.width() <= viewport.width()
        assert pos.y() + card.height() <= viewport.height()
    page.close()


def test_stats_long_heat_range_text_does_not_push_right_cards_out(qapp):
    """真实 NVM 同步后的长范围文案不能撑宽左栏导致右侧卡片被挤出。"""
    page = StatsPage()
    page._heat_range_label.setText(
        "热力图时间范围：键盘 NVM 累计 + 本地实时击键（自计数清零起，无明确起点）· 同步于 2026-12-30 14:18"
    )
    page.resize(1146, 862)
    page.show()
    pump(60)
    viewport = page._scroll.viewport()
    assert page._compact is False
    assert page._scroll.widget().minimumSizeHint().width() <= viewport.width()
    assert not page._scroll.horizontalScrollBar().isVisible()
    pos = page._light_card.mapTo(viewport, QPoint(0, 0))
    assert pos.x() + page._light_card.width() <= viewport.width()
    page.close()


def test_stats_page_resize_toggles_compact_footer(qapp):
    page = StatsPage()
    page.resize(1146, 862)
    page.show()
    pump(60)
    assert page._compact is False
    page.resize(966, 862)
    pump(60)
    assert page._compact is True
    # 紧凑模式同步说明换行完整显示,不与图例/音效控件挤在一行
    assert page._sync_label.geometry().top() >= page._legend.geometry().bottom()
    page.resize(1146, 862)
    pump(60)
    assert page._compact is False
    assert page._sync_label.geometry().top() <= page._legend.geometry().bottom()
    page.close()


# ---------------------------------------------------------------- 按键时序图
def make_lanes(count, now):
    return [
        TimingLane(key=f"K{i:02d}", rows=[
            TimingRow(start_ms=now - 15000 + i * 30, end_ms=now - 14500 + i * 30),
        ])
        for i in range(count)
    ]


def test_timing_chart_grows_downward_and_scrollbar_only_when_needed(qapp):
    panel = TimingChartPanel()
    panel.resize(800, 300)
    panel.show()
    pump(40)
    now = 100000.0

    panel.set_lanes(now, make_lanes(2, now))
    pump(20)
    sb = panel.scroll.verticalScrollBar()
    assert not sb.isVisible()
    assert sb.maximum() == 0
    small_h = panel.canvas.height()
    panel_h = panel.height()

    # 泳道增多:画布向下延伸,容器高度不变,右侧出现纵向滚动条
    panel.set_lanes(now, make_lanes(30, now))
    pump(40)
    assert panel.canvas.height() > small_h
    assert panel.canvas.height() >= 22 + 30 * int(LANE_HEIGHT)
    assert panel.height() == panel_h
    assert sb.isVisible()
    assert sb.maximum() > 0
    assert panel.scroll.verticalScrollBarPolicy().name == "ScrollBarAsNeeded"

    # 滚动条位于组件右侧(滚动视口最右边)
    pos = sb.mapTo(panel.scroll, QPoint(0, 0))
    assert pos.x() + sb.width() >= panel.scroll.width() - 2
    assert pos.x() > 0

    # 可滚动到底部查看最后一条泳道
    sb.setValue(sb.maximum())
    pump(20)
    assert sb.value() == sb.maximum()
    assert sb.value() > 0

    # 继续增加:没有 10 条上限,画布继续向下延伸
    panel.set_lanes(now, make_lanes(61, now))
    pump(40)
    assert panel.canvas.height() >= 22 + 61 * int(LANE_HEIGHT)
    assert sb.maximum() > 0
    panel.close()


def test_diagnostics_timing_chart_scrolls_all_keys(qapp):
    page = DiagnosticsPage()
    page.resize(1146, 862)
    page.show()
    pump(60)
    try:
        assert page.timing_panel.title_label.text() == "按键时序图"
        assert page.timing_btn.text() == "按键时序图"
        close_buttons = [b for b in page.timing_panel.findChildren(QPushButton) if b.text() == "✕"]
        assert close_buttons and "按键时序图" in close_buttons[0].toolTip()
        assert "键盘诊断" not in page.timing_panel.title_label.text()

        keys = ["Esc", "F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10",
                "F11", "F12", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0",
                "A", "B", "C", "D", "E", "F", "G"]
        now = time.monotonic() * 1000.0
        for i, key in enumerate(keys):
            page.handle_key_event(key, True, now - 15000 + i * 40)
            page.handle_key_event(key, False, now - 15000 + i * 40 + 20)
        page._tick()
        pump(80)
        sb = page.timing_panel.scroll.verticalScrollBar()
        assert page.timing_panel.canvas.height() >= 22 + len(keys) * int(LANE_HEIGHT)
        assert sb.isVisible()
        assert sb.maximum() > 0
        # 时序图组件仍在页面可视区域内
        assert page.timing_panel.geometry().bottom() <= page.height()
        sb.setValue(sb.maximum())
        pump(20)
        assert sb.value() == sb.maximum()
    finally:
        page.shutdown()
        page.close()
