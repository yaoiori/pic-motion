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

try:
    from tests import _test_env  # noqa: F401
except ImportError:
    import _test_env  # noqa: F401

from PySide6.QtWidgets import QApplication

from wallpaper_studio import i18n
from wallpaper_studio.app import MainWindow
from wallpaper_studio.catalog import VERSION

app = QApplication.instance() or QApplication([])


class V0312RecommendedCategoryTests(unittest.TestCase):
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

    def test_version_is_v0313(self):
        self.assertEqual(VERSION, "0.53")

    def test_recommended_category_uses_larger_orange_red_two_color_style(self):
        buttons = {name: button for button, name in self.window.home.category_buttons}
        recommended = buttons["推荐特效"]
        style = recommended.styleSheet()

        self.assertIn("#fb923c", style)
        self.assertIn("#ef4444", style)
        self.assertIn("font-size:19px", style)
        self.assertIn("font-weight:850", style)
        self.assertIn("color:#ffffff", style)

        for name, button in buttons.items():
            if name == "推荐特效":
                continue
            self.assertNotIn("#fb923c", button.styleSheet())
            self.assertNotIn("font-size:17px", button.styleSheet())

    def test_recommended_style_survives_english_retranslate(self):
        i18n.set_language("zh")
        self.window.settings["language"] = "zh"
        with patch("wallpaper_studio.app.save_settings"):
            self.window._toggle_language()
            app.processEvents()
            self.window._refresh_layout_after_language()
            app.processEvents()

        buttons = {name: button for button, name in self.window.home.category_buttons}
        recommended = buttons["推荐特效"]
        self.assertEqual(recommended.text(), "Recommended")
        self.assertIn("#ef4444", recommended.styleSheet())
        self.assertIn("font-size:19px", recommended.styleSheet())


if __name__ == "__main__":
    unittest.main(verbosity=2)
