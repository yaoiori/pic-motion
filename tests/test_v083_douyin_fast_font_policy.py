# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from tests import _test_env  # noqa: F401
except ImportError:
    import _test_env  # noqa: F401

from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QLineEdit,
    QListWidget,
    QMenu,
    QMenuBar,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from wallpaper_studio import i18n
import wallpaper_studio.app as app_module
from wallpaper_studio.app import (
    APP_FONT_FAMILIES,
    DEFAULT_FONT_STYLE,
    DOUYIN_FAST_STYLE,
    SYSTEM_SAFE_FONT_FAMILIES,
    MainWindow,
    apply_active_font_policy_to_widget_tree,
    configure_application_font,
    font_style_strategy_for_choice,
    propagate_application_font,
)
from wallpaper_studio.store import DEFAULT_SETTINGS

app = QApplication.instance() or QApplication([])


class V083DouyinFastFontPolicyTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.addCleanup(i18n.set_language, "zh")

    def test_language_controls_fast_strategy(self):
        self.assertEqual(font_style_strategy_for_choice("douyin"), DOUYIN_FAST_STYLE)
        i18n.set_language("en")
        self.assertEqual(font_style_strategy_for_choice("douyin"), DOUYIN_FAST_STYLE)
        i18n.set_language("zh-TW")
        self.assertEqual(font_style_strategy_for_choice("douyin"), DEFAULT_FONT_STYLE)
        self.assertEqual(font_style_strategy_for_choice("auto"), DEFAULT_FONT_STYLE)

    def test_dynamic_and_traditional_widgets_are_safe_font_exceptions(self):
        root = QWidget()
        normal_label = QLabel("普通界面")
        path_edit = QLineEdit()
        path_edit.setObjectName("OutputPathEdit")
        traditional_btn = QLabel("繁體")
        traditional_btn.setObjectName("TraditionalButton")
        star_label = QLabel("⭐")
        star_label.setObjectName("StarText")
        decision_label = QLabel("C:\\素材\\长文件名.png")
        decision_label.setObjectName("InlineDecisionText")
        table = QTableWidget(0, 1)
        text_edit = QTextEdit()
        status_bar = QStatusBar()
        menu_bar = QMenuBar()
        menu = QMenu()
        batch_list = QListWidget()
        effect_list = QListWidget()
        effect_list.setObjectName("EffectList")

        self.assertFalse(app_module._widget_uses_system_font(normal_label))
        for widget in (
            path_edit,
            traditional_btn,
            star_label,
            decision_label,
            table,
            text_edit,
            status_bar,
            batch_list,
        ):
            self.assertTrue(app_module._widget_uses_system_font(widget), widget)
        self.assertFalse(app_module._widget_uses_system_font(menu_bar))
        self.assertFalse(app_module._widget_uses_system_font(menu))
        self.assertFalse(app_module._widget_uses_system_font(effect_list))

        root.close()

    def test_propagation_splits_fast_font_and_safe_fallback(self):
        root = QWidget()
        normal_label = QLabel("开始制作")
        safe_label = QLabel("繁體")
        safe_label.setObjectName("TraditionalButton")
        table = QTableWidget(1, 1)
        table.setItem(0, 0, QTableWidgetItem("C:\\素材\\长路径.png"))
        layout = QVBoxLayout(root)
        layout.addWidget(normal_label)
        layout.addWidget(safe_label)
        layout.addWidget(table)

        propagate_application_font(
            app,
            ["DouyinSans"],
            style_strategy=DOUYIN_FAST_STYLE,
            safe_families=SYSTEM_SAFE_FONT_FAMILIES,
        )

        self.assertIn("DouyinSans", normal_label.font().families())
        self.assertEqual(normal_label.font().styleStrategy(), DOUYIN_FAST_STYLE)
        self.assertEqual(safe_label.font().families(), SYSTEM_SAFE_FONT_FAMILIES)
        self.assertEqual(safe_label.font().styleStrategy(), DOUYIN_FAST_STYLE)
        item = table.item(0, 0)
        self.assertEqual(item.font().families(), SYSTEM_SAFE_FONT_FAMILIES)
        self.assertEqual(item.font().styleStrategy(), DOUYIN_FAST_STYLE)

        root.close()

    def test_lazy_widget_tree_and_new_table_items_keep_safe_font(self):
        root = QWidget()
        layout = QVBoxLayout(root)
        table = QTableWidget(0, 1)
        layout.addWidget(table)

        propagate_application_font(
            app,
            ["DouyinSans"],
            style_strategy=DOUYIN_FAST_STYLE,
            safe_families=SYSTEM_SAFE_FONT_FAMILIES,
        )

        lazy_edit = QLineEdit()
        lazy_edit.setObjectName("OutputPathEdit")
        root.layout().addWidget(lazy_edit)
        apply_active_font_policy_to_widget_tree(root)
        self.assertEqual(lazy_edit.font().families(), SYSTEM_SAFE_FONT_FAMILIES)

        table.insertRow(0)
        table.setItem(0, 0, QTableWidgetItem("新文件名.png"))
        app.processEvents()
        self.assertEqual(table.item(0, 0).font().families(), SYSTEM_SAFE_FONT_FAMILIES)

        root.close()

    def test_real_window_applies_safe_fonts_to_known_dynamic_controls(self):
        window = MainWindow({**DEFAULT_SETTINGS, "language": "zh"})
        window._migration_timer.stop()
        timer = getattr(window, "_font_coverage_timer", None)
        if timer is not None:
            timer.stop()
        try:
            self.assertTrue(window._apply_font_choice("douyin", persist=False))
            app.processEvents()

            self.assertEqual(window.font_combo.font().families(), SYSTEM_SAFE_FONT_FAMILIES)
            self.assertEqual(window.font_combo.font().styleStrategy(), DOUYIN_FAST_STYLE)
            self.assertEqual(window.traditional_btn.font().families(), SYSTEM_SAFE_FONT_FAMILIES)
            self.assertEqual(window.star_label.font().families(), SYSTEM_SAFE_FONT_FAMILIES)
            self.assertEqual(window.home.output_edit.font().families(), SYSTEM_SAFE_FONT_FAMILIES)
            self.assertEqual(window.home.single_file_label.font().families(), SYSTEM_SAFE_FONT_FAMILIES)
            self.assertEqual(window.decision_label.font().families(), SYSTEM_SAFE_FONT_FAMILIES)
            self.assertIn("DouyinSans", window.menu_bar.font().families())

            category = window._ensure_category_page()
            self.assertIn("DouyinSans", category.search.font().families())
            self.assertIn("DouyinSans", category.effect_list.font().families())

            queue = window._ensure_queue_page()
            self.assertEqual(queue.table.font().families(), SYSTEM_SAFE_FONT_FAMILIES)
            self.assertEqual(queue.error_panel.font().families(), SYSTEM_SAFE_FONT_FAMILIES)

            history = window._ensure_history_page()
            self.assertEqual(history.table.font().families(), SYSTEM_SAFE_FONT_FAMILIES)
        finally:
            window.close()
            i18n.set_language("zh")
            app_font = QFont()
            app_font.setFamilies(APP_FONT_FAMILIES)
            app_font.setStyleStrategy(DEFAULT_FONT_STYLE)
            app.setFont(app_font)
            propagate_application_font(app, APP_FONT_FAMILIES)

    def test_startup_saved_fast_font_is_propagated_after_window_construction(self):
        i18n.set_language("zh")
        settings = {**DEFAULT_SETTINGS, "language": "zh", "font_family": "douyin"}
        configure_application_font(app, settings)
        window = MainWindow(settings)
        window._migration_timer.stop()
        timer = getattr(window, "_font_coverage_timer", None)
        if timer is not None:
            timer.stop()
        try:
            self.assertIn("DouyinSans", window.menu_bar.font().families())
            self.assertEqual(window.font_combo.font().families(), SYSTEM_SAFE_FONT_FAMILIES)
            self.assertEqual(window.font_combo.font().styleStrategy(), DOUYIN_FAST_STYLE)
        finally:
            window.close()
            configure_application_font(
                app,
                {**DEFAULT_SETTINGS, "language": "zh", "font_family": "auto"},
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
