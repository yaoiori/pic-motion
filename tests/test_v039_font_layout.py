# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:  # 兼容 python -m unittest discover -s tests 与 tests. 包路径两种方式
    from tests import _test_env  # noqa: F401
except ImportError:
    import _test_env  # noqa: F401

from PySide6.QtWidgets import QApplication, QSizePolicy, QWidget

from wallpaper_studio import i18n
from wallpaper_studio.app import (
    APP_FONT_FAMILIES,
    STYLE_QSS,
    CategoryPage,
    MainWindow,
    configure_application_font,
    font_profile_available,
    get_font_profile,
    resolve_font_family,
    scale_qss_font_sizes,
    select_preferred_font_family,
    visible_font_profiles,
)
from wallpaper_studio.catalog import VERSION

app = QApplication.instance() or QApplication([])


class V039FontAndLayoutTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.window = MainWindow()
        self.window._migration_timer.stop()
        self.window.resize(1280, 720)
        self.window.show()
        app.processEvents()
        self.addCleanup(configure_application_font, app, {"font_family": "auto"})

    def tearDown(self):
        self.window.queue.items.clear()
        self.window.close()
        app.processEvents()
        i18n.set_language("zh")

    def test_version_is_at_least_v039(self):
        version_tuple = tuple(int(part) for part in VERSION.split("."))
        self.assertGreaterEqual(version_tuple, (0, 3, 9))

    def test_language_switcher_and_font_selector_share_top_bar(self):
        menu_bar = self.window.menu_bar
        top_layout = self.window.top_bar.layout()
        self.assertFalse(menu_bar.isNativeMenuBar())
        self.assertIs(self.window.language_btn.parentWidget(), self.window.top_bar)
        self.assertIs(self.window.font_combo.parentWidget(), self.window.top_bar)
        self.assertFalse(hasattr(self.window, "font_label"))
        self.assertEqual(menu_bar.actions()[0].text(), "文件")
        self.assertEqual(
            self.window.language_btn.sizePolicy().horizontalPolicy(),
            QSizePolicy.Policy.Fixed,
        )
        self.assertGreaterEqual(self.window.language_btn.minimumWidth(), 72)
        # 不同内置字体的英文宽度略有差异；按钮保持固定高度并允许 104–112px 的字体度量浮动。
        self.assertGreaterEqual(self.window.language_btn.width(), 104)
        self.assertLessEqual(self.window.language_btn.width(), 112)
        self.assertEqual(self.window.language_btn.height(), 32)
        self.assertLess(self.window.language_btn.x(), 140)
        self.assertLess(
            top_layout.indexOf(self.window.language_btn),
            top_layout.indexOf(self.window.font_combo),
        )
        self.assertLess(
            top_layout.indexOf(self.window.font_combo),
            top_layout.indexOf(menu_bar),
        )
        expected_profiles = visible_font_profiles()
        expected_ids = [profile["id"] for profile in expected_profiles]
        font_ids = [
            self.window.font_combo.itemData(index)
            for index in range(self.window.font_combo.count())
        ]
        self.assertEqual(font_ids, expected_ids)
        self.assertIn("auto", font_ids)
        self.assertNotIn("yahei", font_ids)
        self.assertEqual(self.window.font_combo.currentData(), "auto")
        self.assertEqual(self.window.font_combo.itemText(0), "默认字体")
        self.assertTrue(self.window.font_combo.isEnabled())
        for button, _category in self.window.home.category_buttons:
            self.assertNotIn("&", button.text())

    def test_fonts_are_larger_and_titles_share_color(self):
        qss = STYLE_QSS
        self.assertIn("Alibaba PuHuiTi 3.0", APP_FONT_FAMILIES)
        self.assertIn("Microsoft YaHei UI", APP_FONT_FAMILIES)
        self.assertNotIn("MiSans", APP_FONT_FAMILIES)
        self.assertNotIn("Noto Sans CJK", APP_FONT_FAMILIES)
        self.assertEqual(APP_FONT_FAMILIES.count("Microsoft YaHei UI"), 1)
        self.assertNotIn("Microsoft YaHei", APP_FONT_FAMILIES)
        # 基础 QSS 不写死 font-family；运行时只追加当前选中的单个 family，
        # 避免长字体列表在 QSS polish 阶段重复参与字体匹配。
        self.assertNotIn("font-family", qss)
        self.assertIn("font-size: 16px", qss)
        self.assertIn("font-size: 14px", qss)
        self.assertIn("QLabel#CategoryDesc { font-size: 16px;", qss)
        self.assertIn("QLabel#Title { font-size: 30px; font-weight: 850; color: #0c4a6e; }", qss)
        self.assertIn("QLabel#SectionTitle { font-size: 20px;", qss)
        self.assertIn("QLabel#CategoryName { font-size: 18px;", qss)
        self.assertNotIn("color: #123a5a", qss)

    def test_font_selector_returns_installed_family_on_windows(self):
        family = select_preferred_font_family()
        if sys.platform == "win32":
            self.assertIsNotNone(family)
            self.assertIsInstance(family, str)
            self.assertTrue(family)
        else:
            self.assertIsNone(family)

    def test_configure_application_font_uses_single_family_when_available(self):
        with patch(
            "wallpaper_studio.app.select_preferred_font_family",
            return_value="Microsoft YaHei UI",
        ):
            font = configure_application_font(app, {"font_family": "auto"})
        self.assertEqual(font.families(), ["Microsoft YaHei UI"])
        self.assertNotIn("font-family:", app.styleSheet())

    def test_configure_application_font_preserves_visible_explicit_profile(self):
        # 用户要求恢复抖音/阿里/思源候选；只有独立的“微软雅黑”项合并进默认字体。
        profile = get_font_profile("alibaba")
        if not font_profile_available(profile):
            self.skipTest("Alibaba PuHuiTi is not available in this environment")

        settings = {"font_family": "alibaba"}
        font = configure_application_font(app, settings)
        self.assertEqual(settings["font_family"], "alibaba")
        self.assertEqual(font.families(), [profile["family"]])
        self.assertNotIn("font-family:", app.styleSheet())

    def test_configure_application_font_merges_legacy_yahei_into_auto(self):
        with patch(
            "wallpaper_studio.app.select_preferred_font_family",
            return_value="Microsoft YaHei UI",
        ):
            settings = {"font_family": "yahei"}
            font = configure_application_font(app, settings)
        self.assertEqual(settings["font_family"], "auto")
        self.assertEqual(font.families(), ["Microsoft YaHei UI"])
        self.assertNotIn("font-family:", app.styleSheet())

    def test_invalid_font_setting_falls_back_to_auto(self):
        with patch(
            "wallpaper_studio.app.select_preferred_font_family",
            return_value="Microsoft YaHei UI",
        ):
            family = resolve_font_family("not-installed-profile")
            font = configure_application_font(
                app, {"font_family": "not-installed-profile"}
            )
        self.assertEqual(family, "Microsoft YaHei UI")
        self.assertEqual(font.families(), ["Microsoft YaHei UI"])

    def test_configure_application_font_falls_back_without_long_family_list_on_windows(self):
        with patch("wallpaper_studio.app.select_preferred_font_family", return_value=None):
            font = configure_application_font(app, {"font_family": "auto"})
        if sys.platform == "win32":
            self.assertNotEqual(font.families(), APP_FONT_FAMILIES)
            self.assertEqual(app.styleSheet(), scale_qss_font_sizes(STYLE_QSS))
        else:
            self.assertEqual(font.families(), APP_FONT_FAMILIES)

    def test_font_selector_translates_and_applies_choice(self):
        font_model = self.window.font_combo.model()
        self.window._toggle_language()
        app.processEvents()
        self.assertEqual(i18n.language(), "en")
        self.assertIs(self.window.font_combo.model(), font_model)
        self.assertFalse(hasattr(self.window, "font_label"))
        self.assertEqual(self.window.font_combo.itemText(0), "Default font")
        self.assertTrue(self.window.font_combo.isEnabled())
        self.assertIn("font", self.window.font_combo.toolTip().lower())
        self.assertGreaterEqual(self.window.font_combo.findData("douyin"), 0)
        self.assertGreaterEqual(self.window.font_combo.findData("alibaba"), 0)
        self.assertGreaterEqual(self.window.font_combo.findData("sourcehan"), 0)
        self.assertEqual(self.window.font_combo.findData("yahei"), -1)
        self.assertEqual(self.window.settings["font_family"], "auto")

    def test_category_language_switch_reuses_list_without_reload(self):
        self.window.open_category("块状吸附还原")
        page = self.window.category_page
        page.preview_timer.stop()
        first_item = page.effect_list.item(0)
        first_item_id = first_item.data(0x0100)

        with patch.object(CategoryPage, "set_category") as set_category, \
             patch.object(page, "_load_current_preview") as load_preview, \
             patch.object(i18n, "retranslate_tree", wraps=i18n.retranslate_tree) as retranslate_tree:
            self.window._toggle_language()
            app.processEvents()
            self.window._refresh_layout_after_language()
            app.processEvents()

        set_category.assert_not_called()
        load_preview.assert_not_called()
        retranslate_tree.assert_called_once_with(self.window)
        self.assertEqual(page.effect_list.count(), 4)
        self.assertEqual(page.effect_list.item(0).data(0x0100), first_item_id)
        self.assertEqual(page.effect_list.item(0).text(), "Step Restore 10s")
        self.assertEqual(page.desc_label.text(), "Blocks shift in stages and return along arcs, ending on the complete original image with a steadier rhythm.")

    def test_repeated_language_toggles_keep_visible_widgets_inside_window(self):
        with patch("wallpaper_studio.app.save_settings"):
            for _ in range(6):
                self.window._toggle_language()
                app.processEvents()
            self.window._refresh_layout_after_language()
            app.processEvents()

            self.assertEqual(i18n.language(), "zh")
            self.assertEqual(self.window.centralWidget().width(), self.window.width())
            self.assertTrue(self.window.language_btn.isVisible())
            self.assertLess(self.window.language_btn.x(), 140)
            self._assert_no_visible_widget_out_of_bounds()

            self.window._toggle_language()
            app.processEvents()
            self.window._refresh_layout_after_language()
            app.processEvents()
            self.assertEqual(i18n.language(), "en")
            self._assert_no_visible_widget_out_of_bounds()

            for page in (
                self.window.batch_page,
                self.window.queue_page,
                self.window.history_page,
            ):
                self.window.stack.setCurrentWidget(page)
                app.processEvents()
                self.window._refresh_layout_after_language()
                app.processEvents()
                self._assert_no_visible_widget_out_of_bounds()

            self.window.open_category("块状吸附还原")
            app.processEvents()
            self.window._refresh_layout_after_language()
            app.processEvents()
            self._assert_no_visible_widget_out_of_bounds()
            self.window._show_single_home()

    def _assert_no_visible_widget_out_of_bounds(self):
        out_of_bounds = []
        for widget in self.window.findChildren(QWidget):
            if not widget.isVisible():
                continue
            top_left = widget.mapTo(self.window, widget.rect().topLeft())
            rect = widget.rect().translated(top_left)
            if rect.right() > self.window.width() + 2 or rect.left() < -2:
                text = ""
                if hasattr(widget, "text"):
                    try:
                        text = widget.text()
                    except Exception:
                        pass
                out_of_bounds.append((type(widget).__name__, widget.objectName(), text, rect))

        self.assertEqual(out_of_bounds, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
