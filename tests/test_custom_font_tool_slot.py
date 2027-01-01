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

from PySide6.QtWidgets import QApplication, QPushButton

from wallpaper_studio import i18n
from wallpaper_studio.app import MainWindow
from wallpaper_studio.store import DEFAULT_SETTINGS

app = QApplication.instance() or QApplication([])


class CustomFontToolSlotTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.window = MainWindow({**DEFAULT_SETTINGS, "language": "zh"})
        self.window._migration_timer.stop()
        timer = getattr(self.window, "_font_coverage_timer", None)
        if timer is not None:
            timer.stop()
        self.addCleanup(self.window.close)
        self.addCleanup(i18n.set_language, "zh")

    def test_tools_menu_keeps_reserved_font_tool_action(self):
        action = self.window.custom_font_action

        self.assertIn(action, self.window.tools_menu.actions())
        self.assertEqual(
            [item.text() for item in self.window.tools_menu.actions()],
            ["预设分享", "背景幻灯片一键制作", "自制字体"],
        )
        self.assertEqual(action.text(), "自制字体")
        self.assertFalse(hasattr(self.window, "custom_font_tool_btn"))
        self.assertFalse(
            any(button.text() == "自制字体" for button in self.window.findChildren(QPushButton))
        )

        action.trigger()
        self.assertIn("预留", self.window.statusBar().currentMessage())

    def test_reserved_action_translates_to_english(self):
        with patch("wallpaper_studio.app.save_settings"):
            self.window._set_language("en")
        app.processEvents()

        action = self.window.custom_font_action
        self.assertIn(action, self.window.tools_menu.actions())
        self.assertEqual(action.text(), "Custom Font")

        action.trigger()
        self.assertIn("reserved slot", self.window.statusBar().currentMessage().lower())


if __name__ == "__main__":
    unittest.main(verbosity=2)
