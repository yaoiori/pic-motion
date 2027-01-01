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

from PySide6.QtWidgets import QApplication

from wallpaper_studio.app import (
    EFFECT_ROW_PALETTE,
    STYLE_QSS,
    EffectRow,
    MainWindow,
    scale_qss_font_sizes,
)

app = QApplication.instance() or QApplication([])


class V076EffectPageCompactFontTests(unittest.TestCase):
    def setUp(self):
        self.window = MainWindow()
        self.window._migration_timer.stop()
        self.window.open_category("推荐特效")
        self.page = self.window.category_page

    def tearDown(self):
        self.window.close()

    def test_effect_chips_use_larger_font_in_compact_strip(self):
        self.assertLessEqual(self.page.effect_list.maximumHeight(), 58)
        item = self.page.effect_list.item(0)
        row = self.page.effect_list.itemWidget(item)
        self.assertIsNotNone(row)
        self.assertEqual(row.height(), 42)
        self.assertEqual(row.label.font().pixelSize(), 18)
        self.assertIn("font-size:18px", row.label.styleSheet().replace(" ", ""))
        self.assertEqual(row.duration_label.text(), "10s")
        self.assertLessEqual(item.sizeHint().height(), 54)

    def test_long_effect_name_is_elided_inside_fixed_chip_width(self):
        full_name = "Very Long English Effect Name That Should Stay Within The Chip"
        row = EffectRow(full_name, EFFECT_ROW_PALETTE)
        self.assertEqual(row.width(), 360)
        self.assertTrue(row.label._elided)
        self.assertNotEqual(row.label._display_text, full_name)
        self.assertIn("…", row.label._display_text)
        self.assertEqual(row.full_text, full_name)

    def test_top_search_box_is_compact_with_larger_font(self):
        self.assertEqual(self.page.search.maximumWidth(), 220)
        self.assertEqual(self.page.search.maximumHeight(), 34)
        self.assertEqual(self.page.search.toolTip(), self.page.search.placeholderText())

        scaled_qss = scale_qss_font_sizes(STYLE_QSS)
        search_rule = next(
            line for line in scaled_qss.splitlines()
            if "QLineEdit#EffectSearch" in line
        )
        self.assertIn("font-size: 19px", search_rule)
        self.assertIn("padding: 2px 10px", search_rule)


if __name__ == "__main__":
    unittest.main(verbosity=2)
