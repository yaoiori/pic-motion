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

from PySide6.QtWidgets import QApplication

from wallpaper_studio import i18n
from wallpaper_studio.app import EFFECT_ROW_PALETTE, MACARON_PALETTE, STYLE_QSS, MainWindow
from wallpaper_studio.catalog import CATEGORIES

app = QApplication.instance() or QApplication([])


class V057MacaronCategoryGradientTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.window = MainWindow()
        self.window._migration_timer.stop()
        self.window.resize(1280, 860)
        self.window.show()
        app.processEvents()

    def tearDown(self):
        self.window.queue.items.clear()
        self.window.close()
        app.processEvents()
        i18n.set_language("zh")

    def test_recommended_is_first_and_keeps_orange_gradient(self):
        home = self.window.home
        first_button, first_category = home.category_buttons[0]

        self.assertEqual(first_category, "推荐特效")
        self.assertIs(home.category_grid.itemAtPosition(0, 0).widget(), first_button)
        style = first_button.styleSheet().lower()
        self.assertIn("#fb923c", style)
        self.assertIn("#ef4444", style)
        self.assertIn("font-size:19px", style)
        self.assertIn("font-weight:850", style)

    def test_six_regular_categories_use_distinct_macaron_gradients_without_purple(self):
        home = self.window.home
        regular = home.category_buttons[1:]
        expected_names = [name for name in CATEGORIES if name != "推荐特效"]

        self.assertEqual([name for _button, name in regular], expected_names)
        self.assertEqual(len(regular), len(MACARON_PALETTE))

        for palette, (button, _name) in zip(MACARON_PALETTE, regular):
            style = button.styleSheet().lower()
            self.assertIn("qlineargradient", style)
            self.assertIn(palette["start"].lower(), style)
            self.assertIn(palette["end"].lower(), style)
            self.assertIn(palette["border"].lower(), style)
            self.assertIn(palette["text"].lower(), style)
            for purple in ("#3730a3", "#4338ca", "#6366f1", "#a5b4fc", "#eef2ff", "#f8faff"):
                self.assertNotIn(purple, style)

    def test_grid_position_matches_display_order(self):
        grid = self.window.home.category_grid
        for index, (button, _name) in enumerate(self.window.home.category_buttons):
            self.assertIs(grid.itemAtPosition(index // 5, index % 5).widget(), button)

    def test_english_retranslate_keeps_recommended_first(self):
        home = self.window.home
        with patch("wallpaper_studio.app.save_settings"):
            self.window._toggle_language()
        app.processEvents()

        first_button, first_category = home.category_buttons[0]
        self.assertEqual(i18n.language(), "en")
        self.assertEqual(first_category, "推荐特效")
        self.assertEqual(first_button.text(), "Recommended")
        self.assertIs(home.category_grid.itemAtPosition(0, 0).widget(), first_button)

    def test_effect_rows_align_with_home_category_palette(self):
        from wallpaper_studio.app import effect_palette_for_category

        self.assertEqual(EFFECT_ROW_PALETTE["text"], "#075985")
        self.assertEqual(
            effect_palette_for_category("块状吸附还原")["start"],
            "#e8f7ff",
        )
        self.assertEqual(
            effect_palette_for_category("推荐特效")["pressed_end"],
            "#dc2626",
        )

    def test_interface_stylesheet_keeps_purple_indigo_out_of_text_colors(self):
        forbidden = (
            "#1e1b4b", "#312e81", "#3730a3", "#4338ca", "#4f46e5",
            "#6366f1", "#818cf8", "#a5b4fc", "#c7d2fe", "#eef2ff",
            "#f5f7ff", "#f8faff", "#f6f8ff", "#eef4ff", "#ccd7fb",
        )
        qss = STYLE_QSS.lower()
        source = (ROOT / "wallpaper_studio" / "app.py").read_text(encoding="utf-8").lower()
        for color in forbidden:
            self.assertNotIn(color, qss)
            self.assertNotIn(color, source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
