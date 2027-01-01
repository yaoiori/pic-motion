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

from wallpaper_studio import i18n
from wallpaper_studio.app import (
    EffectRow,
    MainWindow,
    effect_palette_for_category,
    format_effect_duration_short,
    normalize_font_choice,
)
from wallpaper_studio.catalog import EFFECTS_BY_ID, get_effect
from wallpaper_studio.store import DEFAULT_SETTINGS

app = QApplication.instance() or QApplication([])


class V078FontStatusAndShortLabelTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.window = MainWindow({**DEFAULT_SETTINGS, "language": "zh"})
        self.window._migration_timer.stop()
        timer = getattr(self.window, "_font_coverage_timer", None)
        if timer is not None:
            timer.stop()
        self.addCleanup(self.window.close)
        self.addCleanup(self._reset_language)

    def _reset_language(self):
        i18n.set_language("zh")

    def test_removed_fonts_are_absent_and_old_settings_normalize(self):
        ids = [
            self.window.font_combo.itemData(index)
            for index in range(self.window.font_combo.count())
        ]
        self.assertNotIn("tielan", ids)
        self.assertNotIn("zcool_kuaile", ids)
        self.assertEqual(normalize_font_choice("tielan"), "auto")
        self.assertEqual(normalize_font_choice("zcool_kuaile"), "auto")

    def test_category_page_removed_inline_image_status_and_keeps_choose_entry(self):
        self.window.open_category("块状吸附还原")
        page = self.window.category_page

        self.assertFalse(hasattr(page, "image_status"))
        self.assertFalse(hasattr(page, "image_thumb"))
        self.assertFalse(hasattr(page, "image_status_title"))
        self.assertFalse(hasattr(page, "image_status_detail"))
        self.assertEqual(page.choose_btn.text(), "选择图片")

        page.set_mode("batch")
        self.assertEqual(page.choose_btn.text(), "选择图片")

    def test_effect_chips_use_short_name_duration_and_category_palette(self):
        self.window.open_category("块状吸附还原")
        page = self.window.category_page
        item = page.effect_list.item(0)
        row = page.effect_list.itemWidget(item)

        self.assertEqual(item.text(), "逐级吸附还原 10s")
        self.assertIsInstance(row, EffectRow)
        self.assertEqual(row.label.text(), "逐级吸附还原")
        self.assertEqual(row.duration_label.text(), "10s")
        self.assertEqual(row.height(), 42)
        self.assertEqual(row.label.font().pixelSize(), 18)
        self.assertEqual(row.palette, effect_palette_for_category("块状吸附还原"))
        self.assertIn("qlineargradient", row.styleSheet().lower())

        parallax = get_effect("parallax-depth-c")
        self.assertEqual(format_effect_duration_short(parallax), "8s")
        self.assertEqual(
            format_effect_duration_short({"duration": 7.5}),
            "7.5s",
        )

    def test_english_chips_use_short_labels_and_compact_duration(self):
        i18n.set_language("en")
        self.window.open_category("块状吸附还原")
        page = self.window.category_page
        item = page.effect_list.item(0)
        row = page.effect_list.itemWidget(item)

        self.assertEqual(item.text(), "Step Restore 10s")
        self.assertEqual(row.label.text(), "Step Restore")
        self.assertEqual(row.duration_label.text(), "10s")

    def test_replaced_parallax_preview_and_poster_exist(self):
        effect = EFFECTS_BY_ID["parallax-depth-c"]
        preview = ROOT / effect["preview"]
        poster = ROOT / effect["poster"]
        self.assertTrue(preview.is_file())
        self.assertTrue(poster.is_file())
        self.assertGreater(preview.stat().st_size, 500_000)
        self.assertGreater(poster.stat().st_size, 20_000)


if __name__ == "__main__":
    unittest.main()
