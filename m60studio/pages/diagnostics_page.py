# -*- coding: utf-8 -*-
"""键盘诊断页:按键状态 + 抖动诊断 + 按键时序图 + N 键无冲测试 + HID 能力解析。

数据来自主窗口共享的 DeviceLink(串口 K 事件),与固件 M60-Keyboard/firmware-config/m60studio.py 配套。
本页视觉自成一套局部样式表(见 diag_stylesheet),不依赖全局 QSS。
"""
import time
from string import Template
from typing import List, Optional

from PySide6.QtCore import QTimer, Signal, Qt
from PySide6.QtWidgets import (QButtonGroup, QFrame, QGridLayout, QHBoxLayout,
                               QLabel, QPushButton, QScrollArea, QSpinBox,
                               QStackedWidget, QVBoxLayout, QWidget)

from .. import theme
from ..core import device as device_mod
from ..core.diagnostics import (ApmMeter, ChatterDetector, ChatterTracker,
                                RolloverSnapshot, RolloverTracker,
                                TimingRecorder, THRESHOLD_DEFAULT_MS,
                                THRESHOLD_MAX_MS, THRESHOLD_MIN_MS)
from ..core.hid_info import query_m60_hid
from ..core.m60_keys import BY_MATRIX, NKRO_TARGETS
from ..widgets.chatter_dialog import ChatterDetailDialog, format_time_ms
from ..widgets.diag_keyboard import DiagKeyboard
from ..widgets.hid_dialog import HidCapabilityDialog
from ..widgets.timing_chart import TimingChartPanel

_QSS_TEMPLATE = Template("""
QWidget {
    color: $TEXT;
    font-family: "PingFang SC", "Helvetica Neue", sans-serif;
    font-size: 13px;
}
QDialog { background: $DIALOG_BG; }
QFrame#card {
    background: $CARD_BG;
    border: 1px solid $CARD_BORDER;
    border-radius: 18px;
}
QFrame#softCard {
    background: $SOFT_BG;
    border: 1px solid $SOFT_BORDER;
    border-radius: 12px;
}
QFrame#warnCard {
    background: $WARN_BG;
    border: 1px solid $WARN_BORDER;
    border-radius: 10px;
}
QFrame#warnCard:hover { background: $WARN_HOVER; }
QFrame#chatterBar {
    background: $WARN_BG;
    border: 1px solid $WARN_BORDER;
    border-radius: 12px;
}
QFrame#nkroBanner {
    background: $WARN_BG;
    border: 1px solid $WARN_BORDER;
    border-radius: 12px;
}
QLabel { background: transparent; }
QLabel#pageTitle { font-size: 22px; font-weight: 700; }
QLabel#dialogTitle { font-size: 16px; font-weight: 700; }
QLabel#cardTitle { font-size: 14px; font-weight: 600; }
QLabel#sectionTitle { color: $MUTED; font-size: 11px; font-weight: 600; }
QLabel[role="muted"] { color: $MUTED; }
QLabel[role="monoMuted"] {
    color: $MUTED;
    font-family: "SF Mono", Menlo, monospace;
    font-size: 11px;
}
QLabel[role="chip"] {
    background: $CHIP_BG;
    border: 1px solid $CHIP_BORDER;
    border-radius: 6px;
    padding: 1px 7px;
    font-family: "SF Mono", Menlo, monospace;
    font-size: 11px;
    color: $CHIP_TEXT;
}
QLabel#connChip {
    border-radius: 11px;
    padding: 4px 11px;
    font-size: 11px;
    border: 1px solid $CONN_OFF_BORDER;
    color: $MUTED;
    background: $CONN_OFF_BG;
}
QLabel#connChip[state="on"] {
    color: $GREEN;
    border-color: $OK_BORDER;
    background: $OK_BG;
}
QLabel#apmValue {
    font-family: "SF Mono", Menlo, monospace;
    font-size: 14px;
    font-weight: 700;
    color: $ACCENT;
}
QLabel#nkroStatus { color: $WARN; font-weight: 700; font-size: 13px; }
QLabel#nkroKey {
    border: 1px solid $NKRO_KEY_BORDER;
    border-radius: 6px;
    color: $MUTED;
    background: $NKRO_KEY_BG;
    font-family: "SF Mono", Menlo, monospace;
    font-size: 11px;
}
QLabel#nkroKey[lit="true"] {
    border-color: $NKRO_LIT_BORDER;
    color: $WARN;
    background: $NKRO_LIT_BG;
}
QPushButton {
    background: $BTN_BG;
    border: 1px solid $BTN_BORDER;
    border-radius: 10px;
    padding: 6px 12px;
    color: $TEXT;
}
QPushButton:hover { background: $BTN_HOVER; }
QPushButton:pressed { background: $BTN_PRESSED; }
QPushButton:checked {
    background: rgba(92,225,230,0.13);
    border-color: rgba(92,225,230,0.52);
    color: $ACCENT;
}
QPushButton[role="mode"] { padding: 7px 8px; font-size: 12px; }
QPushButton[role="tab"] {
    background: transparent;
    border: 1px solid transparent;
    color: $MUTED;
    padding: 4px 10px;
    border-radius: 8px;
    font-size: 12px;
}
QPushButton[role="tab"]:hover { color: $TEXT; background: $TAB_HOVER; }
QPushButton[role="tab"]:checked {
    color: $ACCENT;
    border-color: rgba(92,225,230,0.42);
    background: rgba(92,225,230,0.09);
}
QPushButton[role="span"] {
    padding: 3px 10px;
    font-size: 11px;
    border-radius: 8px;
    background: $BTN_BG;
}
QPushButton[role="ghost"] {
    background: $GHOST_BG;
    border: 1px solid $GHOST_BORDER;
    padding: 4px 10px;
    font-size: 12px;
    color: $GHOST_TEXT;
}
QPushButton[role="ghost"]:hover { background: $BTN_HOVER; color: $TEXT; }
QPushButton[role="close"] {
    background: transparent;
    border: none;
    padding: 2px 8px;
    font-size: 14px;
    color: $MUTED;
}
QPushButton[role="close"]:hover { color: $TEXT; }
QSpinBox {
    background: $BASE_BG;
    border: 1px solid $BTN_BORDER;
    border-radius: 8px;
    padding: 3px 6px;
    color: $TEXT;
    font-family: "SF Mono", Menlo, monospace;
    font-size: 11px;
}
QSpinBox::up-button, QSpinBox::down-button { width: 14px; border: none; background: transparent; }
QComboBox {
    background: $BASE_BG;
    border: 1px solid $BTN_BORDER;
    border-radius: 8px;
    padding: 5px 10px;
    color: $TEXT;
}
QComboBox::drop-down { border: none; width: 20px; }
QComboBox QAbstractItemView {
    background: $MENU_BG;
    color: $TEXT;
    border: 1px solid $CARD_BORDER;
    selection-background-color: rgba(92,225,230,0.20);
    selection-color: $TEXT;
    outline: none;
}
QScrollArea { background: transparent; border: none; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 2px; }
QScrollBar::handle:vertical {
    background: $SCROLL_HANDLE;
    border-radius: 4px;
    min-height: 24px;
}
QScrollBar::handle:vertical:hover { background: $SCROLL_HOVER; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QPlainTextEdit {
    background: $PLAIN_BG;
    border: 1px solid $PLAIN_BORDER;
    border-radius: 10px;
    color: $PLAIN_TEXT;
    font-family: "SF Mono", Menlo, monospace;
    font-size: 11px;
    padding: 6px;
}
QToolTip {
    background: $TOOLTIP_BG;
    color: $TEXT;
    border: 1px solid $CARD_BORDER;
    padding: 5px 7px;
}
""")


def diag_stylesheet() -> str:
    if theme.is_light():
        values = dict(
            TEXT=theme.TEXT, MUTED=theme.MUTED, ACCENT=theme.ACCENT,
            WARN=theme.WARN, GREEN=theme.GREEN, DIALOG_BG=theme.DIALOG_BG,
            CARD_BG="rgba(255,255,255,0.82)", CARD_BORDER="rgba(15,23,42,0.10)",
            SOFT_BG="rgba(255,255,255,0.72)", SOFT_BORDER="rgba(15,23,42,0.10)",
            WARN_BG="rgba(180,83,9,0.07)", WARN_BORDER="rgba(180,83,9,0.34)",
            WARN_HOVER="rgba(180,83,9,0.13)",
            CHIP_BG="rgba(15,23,42,0.055)", CHIP_BORDER="rgba(15,23,42,0.16)",
            CHIP_TEXT=theme.SOFT_TEXT,
            CONN_OFF_BG="rgba(15,23,42,0.04)", CONN_OFF_BORDER="rgba(15,23,42,0.16)",
            OK_BG="rgba(5,150,105,0.10)", OK_BORDER="rgba(5,150,105,0.42)",
            NKRO_KEY_BG="rgba(15,23,42,0.04)", NKRO_KEY_BORDER="rgba(15,23,42,0.18)",
            NKRO_LIT_BG="rgba(180,83,9,0.14)", NKRO_LIT_BORDER="rgba(180,83,9,0.60)",
            BTN_BG="rgba(15,23,42,0.05)", BTN_BORDER="rgba(15,23,42,0.12)",
            BTN_HOVER="rgba(15,23,42,0.085)", BTN_PRESSED="rgba(15,23,42,0.12)",
            TAB_HOVER="rgba(15,23,42,0.05)",
            GHOST_BG="rgba(15,23,42,0.045)", GHOST_BORDER="rgba(15,23,42,0.10)",
            GHOST_TEXT=theme.SECONDARY,
            BASE_BG="#ffffff", MENU_BG="#ffffff",
            PLAIN_BG="rgba(255,255,255,0.72)", PLAIN_BORDER="rgba(15,23,42,0.10)",
            PLAIN_TEXT=theme.SOFT_TEXT,
            SCROLL_HANDLE="rgba(15,23,42,0.22)", SCROLL_HOVER="rgba(15,23,42,0.36)",
            TOOLTIP_BG="#ffffff",
        )
    else:
        values = dict(
            TEXT=theme.TEXT, MUTED=theme.MUTED, ACCENT=theme.ACCENT,
            WARN=theme.WARN, GREEN=theme.GREEN, DIALOG_BG="#0e1219",
            CARD_BG="rgba(255,255,255,0.038)", CARD_BORDER="rgba(255,255,255,0.075)",
            SOFT_BG="rgba(255,255,255,0.035)", SOFT_BORDER="rgba(255,255,255,0.07)",
            WARN_BG="rgba(255,181,71,0.075)", WARN_BORDER="rgba(255,181,71,0.34)",
            WARN_HOVER="rgba(255,181,71,0.13)",
            CHIP_BG="rgba(255,255,255,0.055)", CHIP_BORDER="rgba(255,255,255,0.13)",
            CHIP_TEXT="#dbe4f0",
            CONN_OFF_BG="rgba(255,255,255,0.035)", CONN_OFF_BORDER="rgba(255,255,255,0.12)",
            OK_BG="rgba(52,211,153,0.09)", OK_BORDER="rgba(52,211,153,0.42)",
            NKRO_KEY_BG="rgba(0,0,0,0.18)", NKRO_KEY_BORDER="rgba(255,255,255,0.18)",
            NKRO_LIT_BG="rgba(255,181,71,0.18)", NKRO_LIT_BORDER="rgba(255,181,71,0.65)",
            BTN_BG="rgba(255,255,255,0.055)", BTN_BORDER="rgba(255,255,255,0.10)",
            BTN_HOVER="rgba(255,255,255,0.09)", BTN_PRESSED="rgba(255,255,255,0.12)",
            TAB_HOVER="rgba(255,255,255,0.045)",
            GHOST_BG="rgba(255,255,255,0.035)", GHOST_BORDER="rgba(255,255,255,0.08)",
            GHOST_TEXT="#b9c3d3",
            BASE_BG="rgba(255,255,255,0.05)", MENU_BG="#151a24",
            PLAIN_BG="rgba(0,0,0,0.28)", PLAIN_BORDER="rgba(255,255,255,0.07)",
            PLAIN_TEXT="#cbd5e1",
            SCROLL_HANDLE="rgba(255,255,255,0.16)", SCROLL_HOVER="rgba(255,255,255,0.26)",
            TOOLTIP_BG="#151a24",
        )
    return _QSS_TEMPLATE.substitute(**values)


class ClickableFrame(QFrame):
    clicked = Signal()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class DiagnosticsPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._link = None
        self.chatter = ChatterDetector(THRESHOLD_DEFAULT_MS)
        self.tracker = ChatterTracker()
        self.timing = TimingRecorder()
        self.rollover = RolloverTracker(NKRO_TARGETS)
        self.apm = ApmMeter()

        self._pressed_keys = set()
        self._seen_keys = set()
        self._entry_rows: List[QWidget] = []
        self._warning_rows: List[QWidget] = []
        self._log_rows: List[QWidget] = []
        self._warning_total = 0
        self._apm_value = -1
        self._follow_diag = True
        self._follow_log = True
        self._legend_dots = []

        self._build_ui()
        self.setStyleSheet(diag_stylesheet())
        theme.subscribe(self._on_theme_changed)

        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    # ------------------------------------------------------------------ 连接
    def set_link(self, link) -> None:
        self._link = link
        if link is None:
            return
        link.connected_changed.connect(self._on_connection)
        if link.is_connected():
            self._on_connection(True)

    def handle_matrix_key(self, matrix_index: int, pressed) -> None:
        """主窗口转发的 M60 矩阵按键事件(索引 + 0/1)。"""
        key = BY_MATRIX.get(matrix_index)
        if key is None:
            return
        ts_ms = time.monotonic() * 1000.0
        self.handle_key_event(key.display, bool(pressed), ts_ms, time.time() * 1000.0)

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 22, 24, 24)
        root.setSpacing(12)

        # 头部
        header = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title = QLabel("键盘诊断")
        title.setObjectName("pageTitle")
        subtitle = QLabel("按键测试 · 抖动诊断 · 按键时序图 · N 键无冲 · HID 设备能力解析")
        subtitle.setProperty("role", "muted")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        header.addLayout(title_col)
        header.addStretch(1)
        self.conn_chip = QLabel("○ 未连接 M60")
        self.conn_chip.setObjectName("connChip")
        self.conn_chip.setProperty("state", "off")
        header.addWidget(self.conn_chip, 0, Qt.AlignVCenter)
        root.addLayout(header)

        # 主体:左(键盘/横幅/阈值) + 右(模式按钮/日志与诊断)
        content = QHBoxLayout()
        content.setSpacing(14)

        left_col = QVBoxLayout()
        left_col.setSpacing(10)

        self.nkro_banner = self._build_nkro_banner()
        self.nkro_banner.setVisible(False)
        left_col.addWidget(self.nkro_banner)

        kb_card = QFrame()
        kb_card.setObjectName("card")
        kb_layout = QVBoxLayout(kb_card)
        kb_layout.setContentsMargins(14, 14, 14, 10)
        kb_layout.setSpacing(8)
        self.keyboard = DiagKeyboard()
        self.keyboard.key_clicked.connect(self._on_key_clicked)
        kb_layout.addWidget(self.keyboard, 1)

        legend = QHBoxLayout()
        legend.setSpacing(8)
        legend.addWidget(self._legend_swatch("pressed", "按下"))
        legend.addSpacing(6)
        legend.addWidget(self._legend_swatch("released", "已释放"))
        legend.addSpacing(6)
        legend.addWidget(self._legend_swatch("untested", "未测试"))
        legend.addSpacing(10)
        clear_btn = QPushButton("清空")
        clear_btn.setProperty("role", "ghost")
        clear_btn.setCursor(Qt.PointingHandCursor)
        clear_btn.clicked.connect(self._clear_history)
        legend.addWidget(clear_btn)
        legend.addStretch(1)
        self.apm_label = QLabel("APM 0")
        self.apm_label.setObjectName("apmValue")
        apm_hint = QLabel("实时每分钟触发次数")
        apm_hint.setProperty("role", "muted")
        legend.addWidget(self.apm_label)
        legend.addSpacing(4)
        legend.addWidget(apm_hint)
        kb_layout.addLayout(legend)
        left_col.addWidget(kb_card, 1)

        self.chatter_bar = self._build_chatter_bar()
        left_col.addWidget(self.chatter_bar)

        content.addLayout(left_col, 1)

        right_panel = QFrame()
        right_panel.setObjectName("card")
        right_panel.setFixedWidth(308)
        panel_layout = QVBoxLayout(right_panel)
        panel_layout.setContentsMargins(14, 14, 12, 12)
        panel_layout.setSpacing(10)

        btn_grid = QGridLayout()
        btn_grid.setHorizontalSpacing(8)
        btn_grid.setVerticalSpacing(8)
        self.chatter_btn = self._mode_button("按键抖动诊断", checkable=True, checked=True)
        self.chatter_btn.toggled.connect(self._on_chatter_toggled)
        self.nkro_btn = self._mode_button("N 键无冲测试", checkable=True)
        self.nkro_btn.toggled.connect(self._on_nkro_toggled)
        self.timing_btn = self._mode_button("按键时序图", checkable=True, checked=True)
        self.timing_btn.toggled.connect(self._on_timing_toggled)
        self.hid_btn = self._mode_button("HID 设备能力解析")
        self.hid_btn.clicked.connect(self._on_hid_clicked)
        btn_grid.addWidget(self.chatter_btn, 0, 0)
        btn_grid.addWidget(self.nkro_btn, 0, 1)
        btn_grid.addWidget(self.timing_btn, 1, 0)
        btn_grid.addWidget(self.hid_btn, 1, 1)
        panel_layout.addLayout(btn_grid)

        tabs_row = QHBoxLayout()
        tabs_row.setSpacing(6)
        self.log_tab = QPushButton("日志")
        self.log_tab.setCheckable(True)
        self.log_tab.setProperty("role", "tab")
        self.log_tab.setCursor(Qt.PointingHandCursor)
        self.diag_tab = QPushButton("诊断")
        self.diag_tab.setCheckable(True)
        self.diag_tab.setChecked(True)
        self.diag_tab.setProperty("role", "tab")
        self.diag_tab.setCursor(Qt.PointingHandCursor)
        tab_group = QButtonGroup(self)
        tab_group.setExclusive(True)
        tab_group.addButton(self.log_tab)
        tab_group.addButton(self.diag_tab)
        tabs_row.addWidget(self.log_tab)
        tabs_row.addWidget(self.diag_tab)
        tabs_row.addStretch(1)
        panel_layout.addLayout(tabs_row)

        self.tab_stack = QStackedWidget()
        self.tab_stack.addWidget(self._build_diag_tab())   # index 0
        self.tab_stack.addWidget(self._build_log_tab())    # index 1
        panel_layout.addWidget(self.tab_stack, 1)
        self.diag_tab.clicked.connect(lambda: self.tab_stack.setCurrentIndex(0))
        self.log_tab.clicked.connect(lambda: self.tab_stack.setCurrentIndex(1))

        content.addWidget(right_panel)
        root.addLayout(content, 1)

        # 底部:按键时序图
        self.timing_panel = TimingChartPanel()
        self.timing_panel.closed.connect(lambda: self.timing_btn.setChecked(False))
        root.addWidget(self.timing_panel)

    def _build_nkro_banner(self) -> QFrame:
        banner = QFrame()
        banner.setObjectName("nkroBanner")
        layout = QVBoxLayout(banner)
        layout.setContentsMargins(14, 10, 12, 10)
        layout.setSpacing(8)

        row1 = QHBoxLayout()
        row1.setSpacing(8)
        self._nkro_instr = QLabel("请同时按住主键区数字行的 10 个键，然后一起松开")
        self._nkro_instr.setStyleSheet("font-weight: 600;")
        row1.addWidget(self._nkro_instr)
        row1.addSpacing(8)
        wiki = QLabel("什么是 N 键无冲？")
        wiki.setProperty("role", "muted")
        wiki.setToolTip("N 键无冲（NKRO）指键盘可同时上报全部按下的按键；6 键无冲最多同时上报 6 个普通键。")
        row1.addWidget(wiki)
        row1.addStretch(1)
        self._nkro_resume = QPushButton("继续")
        self._nkro_resume.setCursor(Qt.PointingHandCursor)
        self._nkro_resume.setVisible(False)
        self._nkro_resume.clicked.connect(self._on_nkro_resume)
        row1.addWidget(self._nkro_resume)
        exit_btn = QPushButton("退出无冲测试")
        exit_btn.setProperty("role", "ghost")
        exit_btn.setCursor(Qt.PointingHandCursor)
        exit_btn.clicked.connect(lambda: self.nkro_btn.setChecked(False))
        row1.addWidget(exit_btn)
        layout.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(6)
        self._nkro_boxes = {}
        for target in NKRO_TARGETS:
            box = QLabel(target)
            box.setObjectName("nkroKey")
            box.setProperty("lit", "false")
            box.setFixedSize(24, 24)
            box.setAlignment(Qt.AlignCenter)
            self._nkro_boxes[target] = box
            row2.addWidget(box)
        row2.addStretch(1)
        self._nkro_status = QLabel("请继续")
        self._nkro_status.setObjectName("nkroStatus")
        row2.addWidget(self._nkro_status)
        layout.addLayout(row2)
        return banner

    def _build_chatter_bar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("chatterBar")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(14, 8, 14, 8)
        layout.setSpacing(8)
        title = QLabel("按键抖动诊断")
        title.setStyleSheet(f"color: {theme.WARN}; font-weight: 600;")
        layout.addWidget(title)
        layout.addSpacing(6)
        threshold_label = QLabel("判定阈值")
        threshold_label.setProperty("role", "muted")
        layout.addWidget(threshold_label)
        self.threshold_spin = QSpinBox()
        self.threshold_spin.setRange(int(THRESHOLD_MIN_MS), int(THRESHOLD_MAX_MS))
        self.threshold_spin.setValue(int(THRESHOLD_DEFAULT_MS))
        self.threshold_spin.setSuffix(" ms")
        self.threshold_spin.setFixedWidth(84)
        self.threshold_spin.setKeyboardTracking(False)
        self.threshold_spin.valueChanged.connect(self._on_threshold_changed)
        layout.addWidget(self.threshold_spin)
        hint = QLabel("同一按键两次按下的间隔小于阈值时，标记为疑似连击（可设置 10–100 ms）")
        hint.setProperty("role", "muted")
        layout.addWidget(hint)
        layout.addStretch(1)
        return bar

    def _build_diag_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(4)

        entries_title = QLabel("最近按键间隔")
        entries_title.setObjectName("sectionTitle")
        layout.addWidget(entries_title)
        entries_scroll = QScrollArea()
        entries_scroll.setWidgetResizable(True)
        entries_scroll.setFrameShape(QFrame.NoFrame)
        entries_container = QWidget()
        self.entries_layout = QVBoxLayout(entries_container)
        self.entries_layout.setContentsMargins(0, 0, 4, 2)
        self.entries_layout.setSpacing(5)
        entries_scroll.setWidget(entries_container)
        entries_scroll.verticalScrollBar().rangeChanged.connect(self._on_diag_range_changed)
        layout.addWidget(entries_scroll, 1)

        warn_title = QLabel("疑似连击记录")
        warn_title.setObjectName("sectionTitle")
        layout.addSpacing(4)
        layout.addWidget(warn_title)
        warnings_scroll = QScrollArea()
        warnings_scroll.setWidgetResizable(True)
        warnings_scroll.setFrameShape(QFrame.NoFrame)
        warnings_scroll.setFixedHeight(150)
        warnings_container = QWidget()
        self.warnings_layout = QVBoxLayout(warnings_container)
        self.warnings_layout.setContentsMargins(0, 0, 4, 0)
        self.warnings_layout.setSpacing(6)
        warnings_scroll.setWidget(warnings_container)
        layout.addWidget(warnings_scroll)

        self._diag_scroll = entries_scroll
        return page

    def _build_log_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        container = QWidget()
        self.log_layout = QVBoxLayout(container)
        self.log_layout.setContentsMargins(0, 4, 4, 4)
        self.log_layout.setSpacing(4)
        self.log_layout.addStretch(1)
        scroll.setWidget(container)
        scroll.verticalScrollBar().rangeChanged.connect(self._on_log_range_changed)
        self._log_scroll = scroll
        return scroll

    def _mode_button(self, text: str, checkable: bool = False,
                     checked: bool = False) -> QPushButton:
        btn = QPushButton(text)
        btn.setCheckable(checkable)
        btn.setChecked(checked)
        btn.setProperty("role", "mode")
        btn.setCursor(Qt.PointingHandCursor)
        btn.setMinimumHeight(34)
        return btn

    def _legend_swatch(self, role: str, text: str) -> QWidget:
        box = QWidget()
        layout = QHBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)
        dot = QLabel()
        dot.setFixedSize(11, 11)
        self._legend_dots.append((dot, role))
        label = QLabel(text)
        label.setProperty("role", "muted")
        layout.addWidget(dot)
        layout.addWidget(label)
        self._style_legend_dots()
        return box

    def _style_legend_dots(self) -> None:
        """图例色块:按下=主色实心,已释放=实体键帽,未测试=虚线幽灵键。"""
        light = theme.is_light()
        for dot, role in self._legend_dots:
            if role == "pressed":
                bg = theme.ACCENT
                border = "rgba(255,255,255,.30)" if not light else "rgba(255,255,255,.55)"
                line_style = "solid"
            elif role == "released":
                bg = "#ffffff" if light else "#2a3345"
                border = "rgba(15,23,42,.45)" if light else "rgba(255,255,255,.24)"
                line_style = "solid"
            else:
                bg = "rgba(255,255,255,.55)" if light else "rgba(255,255,255,.03)"
                border = "rgba(15,23,42,.45)" if light else "rgba(255,255,255,.26)"
                line_style = "dashed"
            dot.setStyleSheet(
                f"background: {bg}; border: 1px {line_style} {border}; border-radius: 3px;"
            )

    def _on_theme_changed(self) -> None:
        self.setStyleSheet(diag_stylesheet())
        self._style_legend_dots()
        for widget in self.findChildren(QWidget):
            widget.style().unpolish(widget)
            widget.style().polish(widget)
            try:
                widget.update()
            except TypeError:
                pass
        self.keyboard.update()
        self.timing_panel.update()

    @staticmethod
    def _set_prop(widget: QWidget, name: str, value: str) -> None:
        widget.setProperty(name, value)
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        widget.update()

    # ------------------------------------------------------------- 事件入口
    def handle_key_event(self, key: str, pressed: bool, ts_ms: float,
                         wall_ms: Optional[float] = None) -> None:
        """处理单个按键事件。ts_ms 为单调时钟毫秒,wall_ms 为墙上时钟毫秒。"""
        wall = time.time() * 1000.0 if wall_ms is None else wall_ms
        if pressed:
            self.apm.record(ts_ms)
            result = self.chatter.down(key, ts_ms)
            if not result.accepted:
                return
            stat = self.tracker.record(key, result, wall, self.chatter.threshold_ms)
            self._seen_keys.add(key)
            self._pressed_keys.add(key)
            self._add_interval_entry(key, result.interval_ms, wall, result.suspicious)
            self._add_log_entry(key, True, wall)
            if result.suspicious and stat is not None:
                self._add_warning(key, result.interval_ms, wall)
            self._refresh_chatter_highlights()
            snap = self.rollover.down(key)
            self._update_nkro_ui(snap)
            self.timing.add(key, True, ts_ms)
        else:
            self.chatter.up(key)
            self._pressed_keys.discard(key)
            self._add_log_entry(key, False, wall)
            snap = self.rollover.up(key)
            self._update_nkro_ui(snap)
            self.timing.add(key, False, ts_ms)
        self.keyboard.set_pressed(self._pressed_keys)
        self.keyboard.set_seen(self._seen_keys)

    # ------------------------------------------------------------- 列表条目
    @staticmethod
    def _chip(text: str) -> QLabel:
        chip = QLabel(text)
        chip.setProperty("role", "chip")
        chip.setAlignment(Qt.AlignCenter)
        return chip

    def _add_interval_entry(self, key: str, interval_ms: Optional[float],
                            wall_ms: float, suspicious: bool) -> None:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(7)
        time_label = QLabel(format_time_ms(wall_ms))
        time_label.setProperty("role", "monoMuted")
        layout.addWidget(time_label)
        layout.addWidget(self._chip(key))
        layout.addStretch(1)
        if interval_ms is None:
            value = QLabel("首次按下")
            value.setProperty("role", "monoMuted")
        else:
            value = QLabel(f"{interval_ms:.1f} ms")
            color = theme.WARN if suspicious else theme.TEXT
            value.setStyleSheet(
                f"color: {color}; font-family: 'SF Mono', Menlo, monospace; font-size: 11px;"
            )
        layout.addWidget(value)
        self.entries_layout.addWidget(row)
        self._entry_rows.append(row)
        while len(self._entry_rows) > 100:
            old = self._entry_rows.pop(0)
            old.setParent(None)
            old.deleteLater()
        self._follow_diag = True

    def _add_warning(self, key: str, interval_ms: float, wall_ms: float) -> None:
        self._warning_total += 1
        self._update_diag_tab_title()
        card = ClickableFrame()
        card.setObjectName("warnCard")
        card.setCursor(Qt.PointingHandCursor)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(10, 7, 10, 7)
        layout.setSpacing(3)
        head = QLabel("Warning · 疑似连击")
        head.setStyleSheet(
            f"color: {theme.WARN}; font-size: 11px; font-weight: 600; background: transparent;"
        )
        layout.addWidget(head)
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(self._chip(key))
        row.addStretch(1)
        interval_caption = QLabel("间隔")
        interval_caption.setProperty("role", "muted")
        row.addWidget(interval_caption)
        interval_label = QLabel(f"{interval_ms:.1f} ms")
        interval_label.setStyleSheet(
            f"color: {theme.WARN}; font-family: 'SF Mono', Menlo, monospace;"
            " font-size: 12px; font-weight: 700; background: transparent;"
        )
        row.addWidget(interval_label)
        layout.addLayout(row)
        card.setToolTip(f"{key} · 间隔 {interval_ms:.1f} ms · 点击查看详情")
        card.clicked.connect(lambda k=key: self._open_chatter_dialog(k))
        self.warnings_layout.insertWidget(0, card)
        self._warning_rows.append(card)
        while len(self._warning_rows) > 100:
            old = self._warning_rows.pop()
            old.setParent(None)
            old.deleteLater()

    def _add_log_entry(self, key: str, pressed: bool, wall_ms: float) -> None:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(7)
        time_label = QLabel(format_time_ms(wall_ms))
        time_label.setProperty("role", "monoMuted")
        layout.addWidget(time_label)
        layout.addWidget(self._chip(key))
        layout.addStretch(1)
        state = QLabel("↓ 按下" if pressed else "↑ 松开")
        if pressed:
            state.setStyleSheet(
                f"color: {theme.ACCENT}; font-size: 11px; font-family: 'SF Mono', Menlo, monospace;"
            )
        else:
            state.setProperty("role", "monoMuted")
        layout.addWidget(state)
        self.log_layout.insertWidget(self.log_layout.count() - 1, row)
        self._log_rows.append(row)
        while len(self._log_rows) > 200:
            old = self._log_rows.pop(0)
            old.setParent(None)
            old.deleteLater()
        self._follow_log = True

    def _update_diag_tab_title(self) -> None:
        self.diag_tab.setText(f"诊断 {self._warning_total}" if self._warning_total else "诊断")

    def _on_diag_range_changed(self, _minimum: int, maximum: int) -> None:
        if self._follow_diag:
            self._diag_scroll.verticalScrollBar().setValue(maximum)

    def _on_log_range_changed(self, _minimum: int, maximum: int) -> None:
        if self._follow_log:
            self._log_scroll.verticalScrollBar().setValue(maximum)

    def _refresh_chatter_highlights(self) -> None:
        stats = {k: s for k, s in self.tracker.all().items() if s.count > 0}
        self.keyboard.set_chatter_stats(stats, self.chatter.threshold_ms)

    # ------------------------------------------------------------- 交互回调
    def _on_connection(self, connected: bool) -> None:
        if connected:
            port = ""
            try:
                port = device_mod.detect().port or ""
            except Exception:
                port = ""
            suffix = f" · {port.rsplit('/', 1)[-1]}" if port else ""
            self.conn_chip.setText(f"● M60 已连接{suffix}")
            self._set_prop(self.conn_chip, "state", "on")
        else:
            self.conn_chip.setText("○ 未连接 M60")
            self._set_prop(self.conn_chip, "state", "off")
            if self.rollover.snapshot().active:
                snap = self.rollover.blur()
                self._update_nkro_ui(snap)

    def _on_chatter_toggled(self, checked: bool) -> None:
        self.chatter_bar.setVisible(checked)
        self.keyboard.set_show_chatter(checked)

    def _on_threshold_changed(self, value: int) -> None:
        if self.chatter.set_threshold(float(value)):
            self._refresh_chatter_highlights()

    def _on_timing_toggled(self, checked: bool) -> None:
        self.timing.clear()
        self.timing_panel.setVisible(checked)

    def _on_nkro_toggled(self, checked: bool) -> None:
        if checked:
            self.nkro_btn.setText("退出无冲测试")
            snap = self.rollover.start()
        else:
            self.nkro_btn.setText("N 键无冲测试")
            snap = self.rollover.stop()
        self._update_nkro_ui(snap)

    def _on_nkro_resume(self) -> None:
        snap = self.rollover.resume()
        self._update_nkro_ui(snap)

    def _update_nkro_ui(self, snap: RolloverSnapshot) -> None:
        self.nkro_banner.setVisible(snap.active)
        if not snap.active:
            return
        self._nkro_resume.setVisible(snap.paused)
        if snap.paused:
            instruction = "已暂停，松开数字键后继续"
        elif snap.waiting:
            instruction = "请先松开所有数字键"
        else:
            instruction = "请同时按住主键区数字行的 10 个键，然后一起松开"
        self._nkro_instr.setText(instruction)
        if snap.peak >= 3:
            self._nkro_status.setText(f"测试到 {snap.peak} 键无冲")
            self._nkro_status.setVisible(True)
        else:
            self._nkro_status.setText("请继续")
            self._nkro_status.setVisible(snap.current > 0)
        for target, box in self._nkro_boxes.items():
            lit = "true" if target in snap.keys else "false"
            if box.property("lit") != lit:
                self._set_prop(box, "lit", lit)

    def _on_key_clicked(self, key: str) -> None:
        self._open_chatter_dialog(key)

    def _open_chatter_dialog(self, key: str) -> None:
        stat = self.tracker.get(key)
        if stat is None or stat.count <= 0:
            return
        dlg = ChatterDetailDialog(stat, self.chatter.threshold_ms, self)
        dlg.setStyleSheet(diag_stylesheet())
        dlg.exec()

    def _on_hid_clicked(self) -> None:
        dlg = HidCapabilityDialog(query_m60_hid(), self)
        dlg.setStyleSheet(diag_stylesheet())
        dlg.exec()

    def _clear_history(self) -> None:
        self.chatter.clear()
        self.tracker.clear()
        self.timing.clear()
        self.apm.reset()
        if self.nkro_btn.isChecked():
            self.nkro_btn.setChecked(False)
        else:
            self.rollover.clear()
        self._pressed_keys.clear()
        self._seen_keys.clear()
        self.keyboard.reset_states()
        self.keyboard.set_pressed(self._pressed_keys)
        self.keyboard.set_seen(self._seen_keys)
        for layout, rows in ((self.entries_layout, self._entry_rows),
                             (self.warnings_layout, self._warning_rows)):
            for row in rows:
                row.setParent(None)
                row.deleteLater()
            rows.clear()
        for row in self._log_rows:
            row.setParent(None)
            row.deleteLater()
        self._log_rows.clear()
        self._warning_total = 0
        self._update_diag_tab_title()
        self._apm_value = -1
        self._follow_diag = True
        self._follow_log = True
        self._diag_scroll.verticalScrollBar().setValue(0)
        self._log_scroll.verticalScrollBar().setValue(0)
        self.apm_label.setText("APM 0")

    # ------------------------------------------------------------------ 时钟
    def _tick(self) -> None:
        now = time.monotonic() * 1000.0
        rate = self.apm.rate_at(now)
        if rate != self._apm_value:
            self._apm_value = rate
            self.apm_label.setText(f"APM {rate}")
        if self.timing_panel.isVisible():
            self.timing.prune(now)
            self.timing_panel.set_lanes(now, self.timing.lanes(now, self.timing_panel.window_ms))

    def shutdown(self) -> None:
        self._timer.stop()
        theme.unsubscribe(self._on_theme_changed)
