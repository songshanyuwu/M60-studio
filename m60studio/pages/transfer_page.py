# -*- coding: utf-8 -*-
"""导入导出页(M7):全部本地数据备份与恢复。"""
from __future__ import annotations

import datetime
import glob
import json
import os
import re

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from .. import theme
from ..core.stats import data_root
from ..widgets.common import Card, Chip, TinyButton, make_label

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CIRCUITPY = "/Volumes/CIRCUITPY"


class TransferPage(QWidget):
    data_imported = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pending_path = None
        self._pending_bundle = None
        self._status = "选择导出或导入操作"

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 22, 24, 24)
        root.setSpacing(16)
        root.addWidget(self._build_topbar())

        grid = QHBoxLayout()
        grid.setSpacing(16)
        left = QVBoxLayout()
        left.setSpacing(16)
        left.addWidget(self._build_export_card())
        left.addWidget(self._build_info_card())
        left.addStretch(1)
        grid.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(16)
        right.addWidget(self._build_import_card())
        right.addStretch(1)
        grid.addLayout(right, 1)
        root.addLayout(grid, 1)

        self._refresh_summary()

    # ---------- 构建 ----------
    def _build_topbar(self) -> QWidget:
        bar = QWidget()
        hl = QHBoxLayout(bar)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(12)
        titles = QVBoxLayout()
        titles.setSpacing(5)
        titles.addWidget(make_label("导入导出", 22, QFont.Weight.DemiBold, spacing=0.2))
        titles.addWidget(make_label(
            "备份与恢复灯光预设、游戏记录、番茄钟配置、数字小键盘层与打字统计",
            12, QFont.Weight.Normal, theme.MUTED,
        ))
        hl.addLayout(titles)
        hl.addStretch(1)
        self._status_chip = Chip('<span style="color:#7c8699">●</span> 就绪')
        hl.addWidget(self._status_chip)
        return bar

    def _build_export_card(self) -> Card:
        card = Card()
        root = QVBoxLayout(card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        head = QWidget()
        hl = QVBoxLayout(head)
        hl.setContentsMargins(18, 16, 18, 0)
        hl.setSpacing(4)
        hl.addWidget(make_label("导出备份", 14, QFont.Weight.DemiBold, spacing=0.2))
        hl.addWidget(make_label("将本机全部 M60 Studio 数据打包为一个 JSON 文件", 11, QFont.Weight.Normal, theme.MUTED))
        root.addWidget(head)
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(18, 12, 18, 16)
        bl.setSpacing(10)
        self._summary_label = make_label("", 12, QFont.Weight.Normal, theme.SOFT_TEXT)
        self._summary_label.setWordWrap(True)
        bl.addWidget(self._summary_label)
        row = QHBoxLayout()
        row.setSpacing(8)
        export_btn = TinyButton("导出全部数据…")
        export_btn.clicked.connect(self._on_export_clicked)
        row.addWidget(export_btn)
        open_btn = TinyButton("打开数据目录")
        open_btn.clicked.connect(self._on_open_dir)
        row.addWidget(open_btn)
        row.addStretch(1)
        bl.addLayout(row)
        self._export_label = make_label("", 11, QFont.Weight.Normal, theme.ACCENT)
        self._export_label.setWordWrap(True)
        bl.addWidget(self._export_label)
        root.addWidget(body)
        return card

    def _build_info_card(self) -> Card:
        card = Card()
        root = QVBoxLayout(card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        head = QWidget()
        hl = QVBoxLayout(head)
        hl.setContentsMargins(18, 16, 18, 0)
        hl.setSpacing(4)
        hl.addWidget(make_label("数据目录", 14, QFont.Weight.DemiBold, spacing=0.2))
        hl.addWidget(make_label("所有配置与统计均保存在本机", 11, QFont.Weight.Normal, theme.MUTED))
        root.addWidget(head)
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(18, 10, 18, 16)
        bl.setSpacing(6)
        path_label = make_label(data_root(), 11, QFont.Weight.Normal, theme.SECONDARY, mono=True)
        path_label.setWordWrap(True)
        bl.addWidget(path_label)
        self._files_label = make_label("", 11, QFont.Weight.Normal, theme.MUTED)
        self._files_label.setWordWrap(True)
        bl.addWidget(self._files_label)
        root.addWidget(body)
        return card

    def _build_import_card(self) -> Card:
        card = Card()
        root = QVBoxLayout(card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        head = QWidget()
        hl = QVBoxLayout(head)
        hl.setContentsMargins(18, 16, 18, 0)
        hl.setSpacing(4)
        hl.addWidget(make_label("导入恢复", 14, QFont.Weight.DemiBold, spacing=0.2))
        hl.addWidget(make_label("从备份文件恢复数据，同名日期统计与配置文件会被覆盖", 11, QFont.Weight.Normal, theme.MUTED))
        root.addWidget(head)
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(18, 12, 18, 16)
        bl.setSpacing(10)
        row = QHBoxLayout()
        row.setSpacing(8)
        choose_btn = TinyButton("选择备份文件…")
        choose_btn.clicked.connect(self._on_choose_import)
        row.addWidget(choose_btn)
        self._import_btn = TinyButton("确认导入")
        self._import_btn.setEnabled(False)
        self._import_btn.clicked.connect(self._on_import_clicked)
        row.addWidget(self._import_btn)
        row.addStretch(1)
        bl.addLayout(row)
        self._import_preview = make_label("尚未选择备份文件", 12, QFont.Weight.Normal, theme.SECONDARY)
        self._import_preview.setWordWrap(True)
        bl.addWidget(self._import_preview)
        self._import_label = make_label("", 11, QFont.Weight.Normal, theme.ACCENT)
        self._import_label.setWordWrap(True)
        bl.addWidget(self._import_label)
        warn = make_label("提示：导入前建议先导出当前数据作为备份。", 11, QFont.Weight.Normal, theme.MUTED2)
        warn.setWordWrap(True)
        bl.addWidget(warn)
        root.addWidget(body)
        return card

    # ---------- 数据收集 ----------
    def _read_json(self, path, default=None):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return default

    def _collect_bundle(self) -> dict:
        root = data_root()
        stats = {}
        stats_dir = os.path.join(root, "stats")
        for path in sorted(glob.glob(os.path.join(stats_dir, "*.json"))):
            name = os.path.splitext(os.path.basename(path))[0]
            if not DATE_RE.match(name):
                continue
            data = self._read_json(path)
            if isinstance(data, dict):
                stats[name] = data
        return {
            "app": "M60 Studio",
            "version": 1,
            "exported_at": datetime.datetime.now().isoformat(timespec="seconds"),
            "stats": stats,
            "light_presets": self._read_json(os.path.join(root, "light_presets.json"), []),
            "game_scores": self._read_json(os.path.join(root, "game_scores.json"), {}),
            "pomodoro": self._read_json(os.path.join(root, "pomodoro.json"), {}),
            "numpad": self._read_json(os.path.join(root, "numpad.json"), {}),
            "settings": self._read_json(os.path.join(root, "settings.json"), {}),
        }

    def _refresh_summary(self):
        root = data_root()
        stats_dir = os.path.join(root, "stats")
        days = [p for p in glob.glob(os.path.join(stats_dir, "*.json"))
                if DATE_RE.match(os.path.splitext(os.path.basename(p))[0])]
        presets = self._read_json(os.path.join(root, "light_presets.json"), [])
        scores = self._read_json(os.path.join(root, "game_scores.json"), {})
        pomo = self._read_json(os.path.join(root, "pomodoro.json"), {})
        numpad = self._read_json(os.path.join(root, "numpad.json"), {})
        settings = self._read_json(os.path.join(root, "settings.json"), {})
        self._summary_label.setText(
            "统计天数：%d 天\n灯光预设：%d 个\n游戏记录：%d 项\n番茄钟配置：%s\n数字小键盘层：%s\n偏好设置：%s" % (
                len(days),
                len(presets) if isinstance(presets, list) else 0,
                len(scores) if isinstance(scores, dict) else 0,
                "已保存" if pomo else "默认",
                "已保存" if numpad else "默认",
                "已保存" if settings else "默认",
            )
        )
        files = []
        for name in ("light_presets.json", "game_scores.json", "pomodoro.json", "numpad.json", "settings.json"):
            if os.path.exists(os.path.join(root, name)):
                files.append(name)
        if days:
            files.append("stats/（%d 天）" % len(days))
        self._files_label.setText("已存在：" + ("、".join(files) if files else "暂无数据文件"))

    # ---------- 导出 ----------
    def export_to(self, path: str) -> bool:
        bundle = self._collect_bundle()
        try:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(bundle, f, ensure_ascii=False, indent=1)
        except OSError as exc:
            self._export_label.setText("导出失败：%s" % exc)
            self._set_status("导出失败", theme.WARM_TEXT)
            return False
        self._export_label.setText("已导出到 %s" % path)
        self._set_status("已导出", theme.MINT)
        self._refresh_summary()
        return True

    def _on_export_clicked(self):
        default = os.path.join(os.path.expanduser("~/Desktop"), "m60-studio-backup-%s.json" % datetime.date.today().isoformat())
        path, _ = QFileDialog.getSaveFileName(self, "导出 M60 Studio 数据", default, "JSON 文件 (*.json)")
        if path:
            if not path.lower().endswith(".json"):
                path += ".json"
            self.export_to(path)

    def _on_open_dir(self):
        try:
            os.makedirs(data_root(), exist_ok=True)
            import subprocess
            subprocess.Popen(["open", data_root()])
        except OSError:
            pass

    # ---------- 导入 ----------
    def _preview_bundle(self, path: str):
        data = self._read_json(path)
        if not isinstance(data, dict):
            self._pending_path = None
            self._pending_bundle = None
            self._import_btn.setEnabled(False)
            self._import_preview.setText("无法读取备份文件：不是有效的 JSON")
            return
        stats = data.get("stats") if isinstance(data.get("stats"), dict) else {}
        presets = data.get("light_presets") if isinstance(data.get("light_presets"), list) else []
        scores = data.get("game_scores") if isinstance(data.get("game_scores"), dict) else {}
        self._pending_path = path
        self._pending_bundle = data
        self._import_btn.setEnabled(True)
        self._import_preview.setText(
            "备份文件：%s\n导出时间：%s\n包含：统计 %d 天 · 灯光预设 %d 个 · 游戏记录 %d 项 · 番茄钟 %s · 小键盘 %s" % (
                os.path.basename(path),
                data.get("exported_at", "未知"),
                len(stats),
                len(presets),
                len(scores),
                "有" if data.get("pomodoro") else "无",
                "有" if data.get("numpad") else "无",
            )
        )
        self._import_label.setText("")

    def _on_choose_import(self):
        path, _ = QFileDialog.getOpenFileName(self, "选择 M60 Studio 备份文件", os.path.expanduser("~/Desktop"), "JSON 文件 (*.json)")
        if path:
            self._preview_bundle(path)

    def _on_import_clicked(self):
        if not self._pending_path:
            return
        answer = QMessageBox.question(
            self,
            "确认导入",
            "导入会覆盖同名日期的统计与配置文件，是否继续？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.import_from(self._pending_path)

    def import_from(self, path: str) -> bool:
        data = self._read_json(path)
        if not isinstance(data, dict):
            self._import_label.setText("导入失败：无法读取备份文件")
            self._set_status("导入失败", theme.WARM_TEXT)
            return False
        root = data_root()
        os.makedirs(root, exist_ok=True)
        stats_dir = os.path.join(root, "stats")
        os.makedirs(stats_dir, exist_ok=True)
        imported = {"stats": 0, "presets": 0, "scores": 0, "pomodoro": False, "numpad": False, "settings": False}

        stats = data.get("stats")
        if isinstance(stats, dict):
            for date_str, day in stats.items():
                if not DATE_RE.match(str(date_str)) or not isinstance(day, dict):
                    continue
                try:
                    with open(os.path.join(stats_dir, "%s.json" % date_str), "w", encoding="utf-8") as f:
                        json.dump(day, f, ensure_ascii=False, indent=1)
                    imported["stats"] += 1
                except OSError:
                    pass

        presets = data.get("light_presets")
        if isinstance(presets, list):
            try:
                with open(os.path.join(root, "light_presets.json"), "w", encoding="utf-8") as f:
                    json.dump(presets, f, ensure_ascii=False, indent=1)
                imported["presets"] = len(presets)
            except OSError:
                pass

        scores = data.get("game_scores")
        if isinstance(scores, dict):
            try:
                with open(os.path.join(root, "game_scores.json"), "w", encoding="utf-8") as f:
                    json.dump(scores, f, ensure_ascii=False, indent=1)
                imported["scores"] = len(scores)
            except OSError:
                pass

        for key, filename in (("pomodoro", "pomodoro.json"), ("numpad", "numpad.json"), ("settings", "settings.json")):
            value = data.get(key)
            if isinstance(value, dict) and value:
                try:
                    with open(os.path.join(root, filename), "w", encoding="utf-8") as f:
                        json.dump(value, f, ensure_ascii=False, indent=1)
                    imported[key] = True
                except OSError:
                    pass

        numpad = data.get("numpad")
        if isinstance(numpad, dict) and numpad and os.path.isdir(CIRCUITPY):
            try:
                with open(os.path.join(CIRCUITPY, "numpad.json"), "w", encoding="utf-8") as f:
                    json.dump(numpad, f, ensure_ascii=False, indent=1)
            except OSError:
                pass

        self._import_label.setText(
            "已导入：统计 %d 天 · 灯光预设 %d 个 · 游戏记录 %d 项%s%s%s" % (
                imported["stats"], imported["presets"], imported["scores"],
                " · 番茄钟" if imported["pomodoro"] else "",
                " · 小键盘" if imported["numpad"] else "",
                " · 偏好设置" if imported["settings"] else "",
            )
        )
        self._set_status("已导入", theme.MINT)
        self._pending_path = None
        self._pending_bundle = None
        self._import_btn.setEnabled(False)
        self._refresh_summary()
        self.data_imported.emit()
        return True

    def _set_status(self, text: str, color: str):
        self._status_chip.setText('<span style="color:%s">●</span> %s' % (color, text))

    def reload_data(self):
        self._refresh_summary()

    def showEvent(self, event):
        self._refresh_summary()
        super().showEvent(event)
