# -*- coding: utf-8 -*-
"""背景幻灯片一键制作对话框。"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel,
    QListWidget, QPushButton, QVBoxLayout,
)

from . import i18n
from .slideshow import create_and_apply_slideshow, is_supported_image


INTERVAL_CHOICES = [
    ("10 秒", 10_000),
    ("30 秒", 30_000),
    ("1 分钟", 60_000),
    ("5 分钟", 300_000),
]


class SlideshowDialog(QDialog):
    def __init__(self, paths: list[str | Path] | None = None, parent=None, *, runner=None):
        super().__init__(parent)
        self._runner = runner
        self.setWindowTitle(i18n.tr("背景幻灯片一键制作"))
        self.setModal(True)
        self.resize(720, 560)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)

        self.title_label = QLabel(i18n.tr("背景幻灯片一键制作"))
        self.title_label.setObjectName("SectionTitle")
        root.addWidget(self.title_label)

        hint = QLabel(i18n.tr(
            "选择多张图片，软件会整理到独立文件夹，并直接应用为 Windows 桌面图片轮播。"
            "该功能不生成 MP4；Windows 原生幻灯片不会播放视频。"
        ))
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        root.addWidget(hint)

        self.image_list = QListWidget()
        self.image_list.setMinimumHeight(240)
        self.image_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.image_list.setTextElideMode(Qt.ElideRight)
        root.addWidget(self.image_list, 1)

        button_row = QHBoxLayout()
        self.add_btn = QPushButton(i18n.tr("添加图片"))
        self.remove_btn = QPushButton(i18n.tr("移除选中"))
        self.clear_btn = QPushButton(i18n.tr("清空列表"))
        self.add_btn.clicked.connect(self.choose_images)
        self.remove_btn.clicked.connect(self.remove_selected)
        self.clear_btn.clicked.connect(self.clear_images)
        button_row.addWidget(self.add_btn)
        button_row.addWidget(self.remove_btn)
        button_row.addWidget(self.clear_btn)
        button_row.addStretch()
        root.addLayout(button_row)

        options_card = QFrame()
        options_card.setObjectName("Card")
        options_layout = QHBoxLayout(options_card)
        options_layout.setContentsMargins(14, 10, 14, 10)
        options_layout.setSpacing(12)

        interval_label = QLabel(i18n.tr("切换间隔"))
        options_layout.addWidget(interval_label)
        self.interval_combo = QComboBox()
        for label, value in INTERVAL_CHOICES:
            self.interval_combo.addItem(i18n.tr(label), value)
        options_layout.addWidget(self.interval_combo)

        self.shuffle_check = QCheckBox(i18n.tr("随机顺序"))
        self.shuffle_check.setChecked(True)
        options_layout.addWidget(self.shuffle_check)
        options_layout.addStretch()
        root.addWidget(options_card)

        self.status_label = QLabel("")
        self.status_label.setObjectName("Hint")
        self.status_label.setProperty("wmFontSafe", True)
        self.status_label.setWordWrap(True)
        root.addWidget(self.status_label)

        action_row = QHBoxLayout()
        action_row.addStretch()
        self.close_btn = QPushButton(i18n.tr("关闭"))
        self.apply_btn = QPushButton(i18n.tr("应用为桌面幻灯片"))
        self.apply_btn.setObjectName("Primary")
        self.close_btn.clicked.connect(self.reject)
        self.apply_btn.clicked.connect(self.apply_slideshow)
        action_row.addWidget(self.close_btn)
        action_row.addWidget(self.apply_btn)
        root.addLayout(action_row)

        if paths:
            self.add_paths(paths)

    def choose_images(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            i18n.tr("选择多张静态图片"),
            "",
            i18n.tr("图片文件 (*.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff);;所有文件 (*.*)"),
        )
        if files:
            self.add_paths(files)

    def add_paths(self, paths: list[str | Path]) -> int:
        existing = {self.image_list.item(i).data(Qt.UserRole) for i in range(self.image_list.count())}
        added = 0
        for raw in paths:
            path = Path(raw)
            if not is_supported_image(path) or not path.is_file():
                continue
            key = str(path)
            if key in existing:
                continue
            existing.add(key)
            self.image_list.addItem(str(path))
            item = self.image_list.item(self.image_list.count() - 1)
            item.setData(Qt.UserRole, key)
            added += 1
        if added:
            self._set_status(i18n.tr("已选择 {n} 张图片。").format(n=self.image_list.count()), error=False)
        return added

    def remove_selected(self) -> None:
        for item in self.image_list.selectedItems():
            self.image_list.takeItem(self.image_list.row(item))

    def clear_images(self) -> None:
        self.image_list.clear()

    def selected_paths(self) -> list[str]:
        return [self.image_list.item(i).data(Qt.UserRole) for i in range(self.image_list.count())]

    def _set_status(self, text: str, *, error: bool) -> None:
        self.status_label.setText(text)
        color = "#b91c1c" if error else "#0369a1"
        self.status_label.setStyleSheet(f"color: {color};")

    def apply_slideshow(self) -> None:
        paths = self.selected_paths()
        if not paths:
            self._set_status(i18n.tr("请至少选择一张图片。"), error=True)
            return

        interval_ms = int(self.interval_combo.currentData())
        shuffle = self.shuffle_check.isChecked()
        self.apply_btn.setEnabled(False)
        try:
            result = create_and_apply_slideshow(
                paths,
                interval_ms=interval_ms,
                shuffle=shuffle,
                runner=self._runner,
            )
        except Exception as exc:  # noqa: BLE001 - 对话框需要把系统 COM 错误显示给用户
            self._set_status(i18n.tr("应用幻灯片失败：{error}").format(error=str(exc)), error=True)
            return
        finally:
            self.apply_btn.setEnabled(True)

        interval_seconds = result.interval_ms // 1000
        self._set_status(
            i18n.tr(
                "已应用 {n} 张图片，每 {seconds} 秒切换；可在 Windows 个性化背景设置中调整。"
            ).format(n=result.image_count, seconds=interval_seconds),
            error=False,
        )
