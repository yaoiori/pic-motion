# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import re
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
from wallpaper_studio.app import (
    STYLE_QSS,
    MainWindow,
    configure_application_font,
    scale_qss_font_sizes,
)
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


class V081TopBarFontAndTraditionalToggleTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.window = MainWindow({**DEFAULT_SETTINGS, "language": "zh"})
        self.window._migration_timer.stop()
        timer = getattr(self.window, "_font_coverage_timer", None)
        if timer is not None:
            timer.stop()
        self.addCleanup(self.window.close)
        self.addCleanup(self._reset_language_and_font)

    def _reset_language_and_font(self):
        i18n.set_language("zh")
        configure_application_font(app, {"font_family": "auto"})

    def test_top_bar_controls_are_two_px_smaller_after_global_scale(self):
        scaled_qss = scale_qss_font_sizes(STYLE_QSS)

        # 全局运行时放大 +3px；v081 顶部控件基础字号再下调 2px，最终比 v080 小 2px。
        self.assertEqual(rule_font_size(scaled_qss, "QMenuBar"), 16)
        self.assertEqual(rule_font_size(scaled_qss, "QMenuBar::item"), 16)
        self.assertEqual(rule_font_size(scaled_qss, "QPushButton#LanguageButton"), 15)
        self.assertEqual(rule_font_size(scaled_qss, "QPushButton#TraditionalButton"), 15)
        self.assertEqual(rule_font_size(scaled_qss, "QComboBox#FontSelector"), 15)

    def test_traditional_button_shows_target_language_after_switch(self):
        self.assertEqual(self.window.language_btn.text(), "English")
        self.assertEqual(self.window.traditional_btn.text(), "繁體")
        self.assertFalse(self.window.traditional_btn.isChecked())

        with patch("wallpaper_studio.app.save_settings"):
            self.window.traditional_btn.click()
            app.processEvents()

        self.assertEqual(i18n.language(), "zh-TW")
        self.assertTrue(self.window.traditional_btn.isChecked())
        self.assertEqual(self.window.traditional_btn.text(), "简体")
        self.assertIn("简体", self.window.traditional_btn.toolTip())

        with patch("wallpaper_studio.app.save_settings"):
            self.window.traditional_btn.click()
            app.processEvents()

        self.assertEqual(i18n.language(), "zh")
        self.assertFalse(self.window.traditional_btn.isChecked())
        self.assertEqual(self.window.traditional_btn.text(), "繁體")

    def test_traditional_button_label_follows_target_language_in_english_mode(self):
        with patch("wallpaper_studio.app.save_settings"):
            self.window._set_language("en")
            app.processEvents()

        self.assertEqual(self.window.language_btn.text(), "中文")
        self.assertEqual(self.window.traditional_btn.text(), "繁體")
        self.assertFalse(self.window.traditional_btn.isChecked())

        with patch("wallpaper_studio.app.save_settings"):
            self.window._set_language("zh-TW")
            app.processEvents()

        self.assertEqual(i18n.language(), "zh-TW")
        self.assertTrue(self.window.traditional_btn.isChecked())
        self.assertEqual(self.window.traditional_btn.text(), "简体")

        with patch("wallpaper_studio.app.save_settings"):
            self.window._toggle_language()
            app.processEvents()

        self.assertEqual(i18n.language(), "en")
        self.assertFalse(self.window.traditional_btn.isChecked())
        self.assertEqual(self.window.traditional_btn.text(), "繁體")
        self.assertNotIn("简体", self.window.traditional_btn.toolTip())


if __name__ == "__main__":
    unittest.main(verbosity=2)
