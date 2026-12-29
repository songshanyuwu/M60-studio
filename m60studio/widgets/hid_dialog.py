# -*- coding: utf-8 -*-
"""HID 设备能力解析对话框(参照 zFrontier 键盘测试器)。"""
import json
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QPlainTextEdit, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from m60studio import theme
from m60studio.core.hid_info import (CAPABILITY_ORDER, CAPABILITY_TITLES,
                                     HidDeviceInfo)

_CAPABILITY_USAGE = {
    "consumer": "Consumer · 0x000C",
    "system": "Generic Desktop · 0x0001:0x0080",
    "media": "Consumer · 0x000C",
    "volume": "Consumer · 0x000C",
    "application_controls": "Consumer · 0x000C",
    "application_launch": "Consumer · 0x000C",
}

_CAPABILITY_DESC = {
    "consumer": "媒体播放、音量与应用启动等控制集合。检测到该集合不代表下面每个具体功能都可用。",
    "system": "电源、睡眠、唤醒等系统控制用途。",
    "media": "播放/暂停、下一曲、上一曲、停止、快进/快退等传输控制用途。",
    "volume": "音量、静音、低音/高音调节等音频控制用途。Usage ID: 0x00E0、0x00E2、0x00E5、0x00E7、0x00E9、0x00EA、0x0152–0x0155。",
    "application_controls": "搜索、主页、后退、前进、停止加载、刷新、书签等应用内导航控制。",
    "application_launch": "启动计算器、浏览器、邮件等应用。",
}


class HidCapabilityDialog(QDialog):
    def __init__(self, info: Optional[HidDeviceInfo], parent=None):
        super().__init__(parent)
        self.setWindowTitle("HID 设备能力解析")
        self.setModal(True)
        self.resize(720, 760)
        self.setMinimumSize(620, 560)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(12)

        header = QHBoxLayout()
        title = QLabel("HID 设备能力解析")
        title.setObjectName("dialogTitle")
        header.addWidget(title)
        header.addStretch(1)
        close_btn = QPushButton("关闭")
        close_btn.setProperty("role", "ghost")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self.reject)
        header.addWidget(close_btn)
        root.addLayout(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        content = QWidget()
        scroll.setWidget(content)
        body = QVBoxLayout(content)
        body.setContentsMargins(0, 0, 6, 0)
        body.setSpacing(14)
        root.addWidget(scroll, 1)

        if info is None:
            missing = QLabel("未发现 M60 HID 设备。\n请确认键盘已通过 USB 连接并重新打开本窗口。")
            missing.setWordWrap(True)
            missing.setProperty("role", "muted")
            body.addWidget(missing)
            body.addStretch(1)
            return

        body.addWidget(self._section_label("HID 设备"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(7)
        rows = [
            ("设备名称", info.product_name or "未提供"),
            ("VID / PID", f"0x{info.vendor_id:04X} / 0x{info.product_id:04X}"),
            ("厂商", info.manufacturer or "未提供"),
            ("序列号", info.serial_number or "未提供"),
            ("版本", info.version_string),
            ("主用途", f"0x{info.primary_usage_page:04X}:0x{info.primary_usage:04X}"),
        ]
        for r, (name, value) in enumerate(rows):
            key_label = QLabel(name)
            key_label.setProperty("role", "muted")
            val_label = QLabel(value)
            val_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
            grid.addWidget(key_label, r, 0, Qt.AlignLeft)
            grid.addWidget(val_label, r, 1, Qt.AlignLeft)
        grid.setColumnStretch(1, 1)
        body.addLayout(grid)

        body.addWidget(self._section_label("键盘功能"))
        caps = info.capabilities
        declared = [key for key in CAPABILITY_ORDER if caps.get(key)]
        missing_caps = [key for key in CAPABILITY_ORDER if not caps.get(key)]
        if not declared:
            none_label = QLabel("未检出以上功能类别声明。")
            none_label.setProperty("role", "muted")
            body.addWidget(none_label)
        for key in declared:
            body.addWidget(self._capability_row(key))
        if missing_caps:
            missing_label = QLabel("未声明：" + "、".join(CAPABILITY_TITLES[k] for k in missing_caps))
            missing_label.setProperty("role", "muted")
            missing_label.setWordWrap(True)
            body.addWidget(missing_label)

        footnote = QLabel(
            "结果依据 macOS IOKit 读取的 HID 报告描述符得出。检出表示存在相应集合、"
            "用途或包含该用途的范围，不等同于功能实测通过。"
        )
        footnote.setWordWrap(True)
        footnote.setProperty("role", "muted")
        body.addWidget(footnote)

        body.addWidget(self._section_label("HID 集合与报告"))
        collections_edit = QPlainTextEdit()
        collections_edit.setReadOnly(True)
        collections_edit.setPlainText(json.dumps(
            info.collections_json_data(), ensure_ascii=False, indent=2))
        collections_edit.setMinimumHeight(170)
        body.addWidget(collections_edit)

        body.addWidget(self._section_label("报告描述符"))
        desc_edit = QPlainTextEdit()
        desc_edit.setReadOnly(True)
        desc_edit.setPlainText(info.descriptor_hex)
        desc_edit.setFixedHeight(78)
        body.addWidget(desc_edit)
        body.addStretch(1)

    @staticmethod
    def _section_label(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("sectionTitle")
        return label

    @staticmethod
    def _capability_row(key: str) -> QFrame:
        row = QFrame()
        row.setObjectName("softCard")
        row.setToolTip(_CAPABILITY_DESC.get(key, ""))
        layout = QHBoxLayout(row)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(10)
        text_box = QVBoxLayout()
        text_box.setSpacing(1)
        title = QLabel(CAPABILITY_TITLES.get(key, key))
        title.setStyleSheet("font-weight: 600;")
        usage = QLabel(_CAPABILITY_USAGE.get(key, ""))
        usage.setProperty("role", "muted")
        text_box.addWidget(title)
        text_box.addWidget(usage)
        layout.addLayout(text_box)
        layout.addStretch(1)
        check = QLabel("✓")
        check.setStyleSheet(f"color: {theme.GREEN}; font-size: 15px; font-weight: 700;")
        layout.addWidget(check)
        return row
