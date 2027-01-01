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

try:  # 兼容 python -m unittest discover -s tests 与 tests. 包路径两种方式
    from tests import _test_env  # noqa: F401
except ImportError:
    import _test_env  # noqa: F401

from PySide6.QtWidgets import QApplication

from wallpaper_studio import i18n
from wallpaper_studio.app import STYLE_QSS, MainWindow
from wallpaper_studio.catalog import CATEGORIES

app = QApplication.instance() or QApplication([])


class V055FontScaleAndDescBoxTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.window = MainWindow()
        self.window._migration_timer.stop()

    def tearDown(self):
        self.window.queue.items.clear()
        self.window.close()
        i18n.set_language("zh")

    def test_global_type_scale_is_larger_but_secondary_meta_stays_compact(self):
        qss = STYLE_QSS
        self.assertIn("QWidget { font-size: 16px;", qss)
        self.assertIn("QPushButton {", qss)
        self.assertIn("font-size: 15px;", qss)
        self.assertIn("QLabel#CategoryDesc { font-size: 16px;", qss)
        self.assertIn("QLabel#CategoryMeta { font-size: 13px;", qss)
        self.assertIn("QLabel#CategoryName { font-size: 18px;", qss)

    def test_effect_description_box_is_tighter_after_font_increase(self):
        self.window.open_category("块状吸附还原")
        page = self.window.category_page
        box = page.info_box
        layout = box.layout()

        self.assertEqual(box.maximumHeight(), 56)
        self.assertLessEqual(layout.contentsMargins().top(), 6)
        self.assertLessEqual(layout.contentsMargins().bottom(), 6)
        self.assertEqual(layout.spacing(), 10)
        self.assertEqual(box.height(), 56)
        self.assertTrue(page.desc_label.text())
        self.assertTrue(page.meta_label.text())

    def test_every_effect_keeps_compact_description_contract(self):
        for category in CATEGORIES:
            self.window.open_category(category)
            page = self.window.category_page
            self.assertEqual(page.info_box.maximumHeight(), 56)
            for row in range(page.effect_list.count()):
                page.effect_list.setCurrentRow(row)
                page.preview_timer.stop()
                page._refresh_detail_text()
                self.assertTrue(page.desc_label.text(), f"{category} row {row} missing description")
                self.assertTrue(page.meta_label.text(), f"{category} row {row} missing meta")
                self.assertLessEqual(page.info_box.layout().contentsMargins().top(), 7)
                self.assertLessEqual(page.info_box.layout().contentsMargins().bottom(), 7)


if __name__ == "__main__":
    unittest.main()
