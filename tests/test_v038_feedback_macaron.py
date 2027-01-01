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

from PySide6.QtWidgets import QApplication, QMenu

from wallpaper_studio import i18n
from wallpaper_studio.app import MainWindow
from wallpaper_studio.catalog import VERSION

app = QApplication.instance() or QApplication([])


class V038FeedbackAndMacaronTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.window = MainWindow()
        self.window._migration_timer.stop()

    def tearDown(self):
        self.window.queue.items.clear()
        self.window.close()
        i18n.set_language("zh")

    def _help_menu(self, title: str) -> QMenu:
        menus = self.window.menu_bar.findChildren(QMenu)
        return next(menu for menu in menus if menu.title() == title)

    def test_feedback_entries_are_grouped_under_one_menu(self):
        help_menu = self._help_menu("帮助")
        top_texts = [action.text() for action in help_menu.actions()]

        self.assertIn("反馈与链接", top_texts)
        self.assertNotIn("提交 Bug", top_texts)
        self.assertNotIn("功能建议", top_texts)
        self.assertNotIn("反馈邮箱", top_texts)
        self.assertNotIn("GitHub 仓库", top_texts)
        self.assertNotIn("作者主页", top_texts)

        feedback_menu = next(
            menu for menu in help_menu.findChildren(QMenu)
            if menu.title() == "反馈与链接"
        )
        feedback_texts = [action.text() for action in feedback_menu.actions()]
        self.assertTrue(any("提交 Bug / 功能建议" in text for text in feedback_texts))
        self.assertTrue(any("GitHub" in text for text in feedback_texts))
        self.assertEqual(len(feedback_texts), 2)

    def test_category_effects_use_macaron_colors_and_compact_info_box(self):
        self.window.open_category("块状吸附还原")
        page = self.window.category_page

        self.assertEqual(page.effect_list.objectName(), "EffectList")
        self.assertEqual(page.effect_list.count(), 4)
        first_item = page.effect_list.item(0)
        first_row = page.effect_list.itemWidget(first_item)
        self.assertIsNotNone(first_row)
        self.assertEqual(first_row.palette["text"], "#075985")
        self.assertEqual(first_row.palette["start"], "#e8f7ff")
        self.assertTrue(first_item.isSelected())
        self.assertIn("qlineargradient", first_row.styleSheet().lower())
        self.assertIn("#0369a1", first_row.styleSheet().lower())
        self.assertIn("#ffffff", first_row.label.styleSheet().lower())

        self.assertIsNone(page.desc_label.parentWidget())
        self.assertTrue(page.desc_label.isHidden())
        self.assertIsNone(page.meta_label.parentWidget())
        self.assertTrue(page.meta_label.isHidden())
        self.assertLessEqual(page.info_box.maximumHeight(), 56)
        self.assertLessEqual(page.info_box.layout().contentsMargins().top(), 6)
        self.assertLessEqual(page.info_box.layout().contentsMargins().bottom(), 6)
        self.assertEqual(page.info_box.layout().spacing(), 10)

        home = self.window.home
        first_button, first_category = home.category_buttons[0]
        regular_style = home.category_buttons[1][0].styleSheet()
        recommended_style = first_button.styleSheet()
        self.assertEqual(first_category, "推荐特效")
        self.assertIn("qlineargradient", regular_style.lower())
        self.assertNotIn("#3730a3", regular_style.lower())
        self.assertNotIn("#3730a3", first_row.styleSheet().lower())
        self.assertNotIn("#3730a3", first_row.label.styleSheet().lower())
        self.assertIn("#fb923c", recommended_style.lower())
        self.assertIn("#ef4444", recommended_style.lower())

    def test_feedback_menu_translates_to_english(self):
        with patch("wallpaper_studio.app.save_settings"):
            self.window._toggle_language()

        self.assertEqual(i18n.language(), "en")
        help_menu = self._help_menu("Help")
        feedback_menu = next(
            menu for menu in help_menu.findChildren(QMenu)
            if menu.title() == "Feedback & links"
        )
        texts = [action.text() for action in feedback_menu.actions()]
        self.assertTrue(any("Report a bug" in text for text in texts))
        self.assertTrue(any("GitHub" in text for text in texts))

    def test_version_is_at_least_v038(self):
        version_tuple = tuple(int(part) for part in VERSION.split("."))
        self.assertGreaterEqual(version_tuple, (0, 3, 8))


if __name__ == "__main__":
    unittest.main(verbosity=2)
