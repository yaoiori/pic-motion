# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import re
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

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from wallpaper_studio import i18n
from wallpaper_studio.app import STYLE_QSS, MainWindow, scale_qss_font_sizes
from wallpaper_studio.store import DEFAULT_SETTINGS

app = QApplication.instance() or QApplication([])


def rule_font_size(qss: str, selector: str) -> int:
    pattern = re.compile(
        rf"{re.escape(selector)}\s*\{{[^}}]*?font-size:\s*(\d+)px",
        re.IGNORECASE | re.DOTALL,
    )
    match = pattern.search(qss)
    assert match is not None, f"missing font-size rule for {selector}"
    return int(match.group(1))


class V086PreviewHeadingTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.window = MainWindow({**DEFAULT_SETTINGS, "language": "zh"})
        self.window._migration_timer.stop()
        timer = getattr(self.window, "_font_coverage_timer", None)
        if timer is not None:
            timer.stop()
        self.window.open_category("波浪流体与轻故障")
        self.page = self.window.category_page
        self.page.preview_timer.stop()
        self.addCleanup(self.window.close)
        self.addCleanup(self._reset_language)

    def _reset_language(self):
        i18n.set_language("zh")

    def test_preview_heading_is_centered_above_preview_stage(self):
        self.assertEqual(self.page.preview_heading.text(), "效果预览界面")
        self.assertEqual(self.page.preview_heading.objectName(), "PreviewHeading")
        self.assertEqual(
            self.page.preview_heading.alignment() & Qt.AlignHCenter,
            Qt.AlignHCenter,
        )

        layout = self.page.layout()
        heading_index = layout.indexOf(self.page.preview_heading)
        stage_index = layout.indexOf(self.page.preview_stage)
        self.assertGreaterEqual(heading_index, 0)
        self.assertGreater(stage_index, heading_index)

    def test_category_series_title_is_smaller_than_preview_heading(self):
        self.assertEqual(self.page.title.objectName(), "CategoryPageTitle")
        self.assertEqual(self.page.title.text(), "波浪流体")

        scaled_qss = scale_qss_font_sizes(STYLE_QSS)
        title_px = rule_font_size(scaled_qss, "QLabel#CategoryPageTitle")
        heading_px = rule_font_size(scaled_qss, "QLabel#PreviewHeading")
        self.assertEqual(title_px, 21)
        self.assertEqual(heading_px, 29)
        self.assertLess(title_px, heading_px)

    def test_preview_heading_translates_for_english_and_traditional(self):
        i18n.set_language("en")
        self.page.retranslate()
        self.assertEqual(self.page.preview_heading.text(), "Effect Preview")

        i18n.set_language("zh-TW")
        self.page.retranslate()
        self.assertEqual(self.page.preview_heading.text(), "效果預覽介面")


if __name__ == "__main__":
    unittest.main()
