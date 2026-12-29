# -*- coding: utf-8 -*-
"""单键疑似连击详情对话框:统计数据、连击记录与排查建议。"""
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QFrame, QGridLayout, QHBoxLayout,
                               QLabel, QPushButton, QVBoxLayout)

from m60studio.core.diagnostics import KeyChatterStat

_ADVICE = {
    "unknown": "<p>选择键盘类型后查看对应的排查建议。</p>",
    "mechanical": (
        "<p><b>可能原因</b>：机械轴触点氧化、进灰、轴座或焊点接触不良，"
        "会产生短时间断开又重新接通的抖动。</p>"
        "<ol>"
        "<li>断电后检查轴体是否插到位；若支持热插拔，重新插好或与已知正常的兼容轴体互换。"
        "若现象随轴体移动，可考虑更换轴体；若仍在原键位，请检查轴座或 PCB。</li>"
        "<li>按厂商说明清洁，请勿向触点喷入液体或润滑剂。</li>"
        "<li>使用厂商推荐的固件 / 去抖设置。增大去抖时间能以延迟为代价减少连按，"
        "但无法修复损坏的触点。</li>"
        "</ol>"
    ),
    "hall": (
        "<p><b>可能原因</b>：触发点 / Rapid Trigger 设置过浅，或 ADC 供电噪声导致读数抖动。</p>"
        "<ol>"
        "<li>在配置软件中加深触发点，或增大 Rapid Trigger 的按下 / 释放距离，"
        "再次测试。</li>"
        "<li>尝试已知正常的数据线并直连 USB 端口，绕过 Hub 集线器。</li>"
        "</ol>"
    ),
}


def format_time_ms(epoch_ms: float) -> str:
    dt = datetime.fromtimestamp(epoch_ms / 1000.0)
    return dt.strftime("%H:%M:%S.") + f"{dt.microsecond // 1000:03d}"


def _fmt_duration(stat: KeyChatterStat) -> str:
    if stat.count <= 1 or stat.min_interval_ms == stat.max_interval_ms:
        return f"{stat.min_interval_ms:.1f} ms"
    return f"{stat.min_interval_ms:.1f} ms – {stat.max_interval_ms:.1f} ms"


class ChatterDetailDialog(QDialog):
    def __init__(self, stat: KeyChatterStat, threshold_ms: float, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"{stat.key} · 疑似按键连击")
        self.setModal(True)
        self.resize(520, 620)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(10)

        header = QHBoxLayout()
        title = QLabel(f"{stat.key} · 疑似按键连击")
        title.setObjectName("dialogTitle")
        header.addWidget(title)
        header.addStretch(1)
        close_btn = QPushButton("关闭")
        close_btn.setProperty("role", "ghost")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self.reject)
        header.addWidget(close_btn)
        root.addLayout(header)

        stats_card = QFrame()
        stats_card.setObjectName("softCard")
        grid = QGridLayout(stats_card)
        grid.setContentsMargins(14, 10, 14, 10)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(6)
        rows = [
            ("检测到抖动/总共按键次数", f"{stat.count}/{stat.presses}"),
            ("连击间隔时间", _fmt_duration(stat)),
            ("连击时间阈值", f"< {threshold_ms:.0f} ms"),
        ]
        for r, (name, value) in enumerate(rows):
            key_label = QLabel(name)
            key_label.setProperty("role", "muted")
            val_label = QLabel(value)
            val_label.setStyleSheet("font-weight: 600;")
            grid.addWidget(key_label, r, 0)
            grid.addWidget(val_label, r, 1, Qt.AlignRight)
        root.addWidget(stats_card)

        disclaimer = QLabel(
            "诊断通过检测连击时间间隔得出，并不说明硬件必然存在故障。"
            "飞快的连按、宏或磁轴快速触发也可能触发本诊断告警。"
        )
        disclaimer.setWordWrap(True)
        disclaimer.setProperty("role", "muted")
        root.addWidget(disclaimer)

        log_title = QLabel("疑似连击记录")
        log_title.setObjectName("sectionTitle")
        root.addWidget(log_title)
        log_card = QFrame()
        log_card.setObjectName("softCard")
        log_grid = QGridLayout(log_card)
        log_grid.setContentsMargins(12, 8, 12, 8)
        log_grid.setHorizontalSpacing(16)
        log_grid.setVerticalSpacing(4)
        for c, head in enumerate(("时间", "间隔", "阈值")):
            h = QLabel(head)
            h.setProperty("role", "muted")
            log_grid.addWidget(h, 0, c, Qt.AlignLeft)
        events = list(stat.recent)[-8:]
        if not events:
            empty = QLabel("暂无记录")
            empty.setProperty("role", "muted")
            log_grid.addWidget(empty, 1, 0, 1, 3)
        for r, ev in enumerate(events, start=1):
            t = QLabel(format_time_ms(ev.time_ms))
            t.setStyleSheet("font-family: 'SF Mono', Menlo, monospace; font-size: 11px;")
            i = QLabel(f"{ev.interval_ms:.1f} ms")
            i.setStyleSheet("font-family: 'SF Mono', Menlo, monospace; font-size: 11px;")
            th = QLabel(f"< {ev.threshold_ms:.0f} ms")
            th.setProperty("role", "muted")
            log_grid.addWidget(t, r, 0)
            log_grid.addWidget(i, r, 1)
            log_grid.addWidget(th, r, 2)
        log_grid.setColumnStretch(0, 1)
        root.addWidget(log_card)
        root.addStretch(1)

        advice_title = QLabel("如何消除连击？")
        advice_title.setObjectName("sectionTitle")
        root.addWidget(advice_title)
        row = QHBoxLayout()
        combo_label = QLabel("键盘类型")
        combo_label.setProperty("role", "muted")
        self._combo = QComboBox()
        self._combo.addItem("不确定", "unknown")
        self._combo.addItem("机械键盘（如 MX 轴、MX 矮轴）", "mechanical")
        self._combo.addItem("磁轴", "hall")
        self._combo.setMinimumWidth(220)
        row.addWidget(combo_label)
        row.addWidget(self._combo)
        row.addStretch(1)
        root.addLayout(row)
        self._advice = QLabel(_ADVICE["unknown"])
        self._advice.setWordWrap(True)
        self._advice.setTextFormat(Qt.RichText)
        root.addWidget(self._advice)
        self._combo.currentIndexChanged.connect(self._on_type_changed)
        self._combo.setCurrentIndex(1)  # M60 为机械键盘,默认给出对应建议
        self._on_type_changed(1)

    def _on_type_changed(self, index: int) -> None:
        key = self._combo.itemData(index) or "unknown"
        self._advice.setText(_ADVICE.get(key, _ADVICE["unknown"]))
