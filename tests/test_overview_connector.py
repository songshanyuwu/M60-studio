# -*- coding: utf-8 -*-
"""布局总览:跨层连接线只能出现在层板之间的空隙,不能穿过键帽/字符区域。"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from m60studio.pages.overview_page import StackedLayersWidget


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def plate_span(g, layer):
    top = g["origin_y"] + layer * g["step"] + 0.05 * g["uy"]
    bottom = g["origin_y"] + layer * g["step"] + 5.05 * g["uy"]
    return top, bottom


@pytest.mark.parametrize("layers", [[0, 1, 2, 3, 4], [0, 2], [1, 4], [0, 1, 4], [2]])
def test_connector_segments_stay_in_gaps(qapp, layers):
    w = StackedLayersWidget()
    w.resize(800, 700)
    w.set_bright_layers(layers)
    g = w._compute_geom(float(w.width()))
    visible = sorted(layers)
    segs = w._connector_segments(visible, g)
    assert len(segs) == max(0, len(visible) - 1)
    for y0, y1 in segs:
        assert y1 > y0
        for layer in visible:
            top, bottom = plate_span(g, layer)
            # 线段必须完全位于任一可见层板之外(纯空隙区)
            assert y1 <= top or y0 >= bottom, (
                "connector segment overlaps key plate:", layers, layer, (y0, y1), (top, bottom)
            )


def test_connector_segment_with_hidden_slot_spans_blank_only(qapp):
    w = StackedLayersWidget()
    w.resize(800, 700)
    w.set_bright_layers([0, 4])
    g = w._compute_geom(float(w.width()))
    segs = w._connector_segments([0, 4], g)
    assert len(segs) == 1
    y0, y1 = segs[0]
    top0, bottom0 = plate_span(g, 0)
    top4, bottom4 = plate_span(g, 4)
    assert y0 >= bottom0
    assert y1 <= top4
