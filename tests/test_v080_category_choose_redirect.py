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
from wallpaper_studio.store import DEFAULT_SETTINGS

app = QApplication.instance() or QApplication([])


class V080CategoryChooseRedirectTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.window = MainWindow({**DEFAULT_SETTINGS, "language": "zh"})
        self.window._migration_timer.stop()
        self.window.queue.warmup.start = lambda: None
        timer = getattr(self.window, "_font_coverage_timer", None)
        if timer is not None:
            timer.stop()
        self.addCleanup(self.window.close)
        self.addCleanup(lambda: i18n.set_language("zh"))

    def _open_category(self):
        self.window.open_category("块状吸附还原")
        return self.window.category_page

    def test_single_mode_returns_home_and_uses_home_choose_button(self):
        page = self._open_category()
        self.window.current_mode = "single"

        with patch(
            "wallpaper_studio.app.QFileDialog.getOpenFileName",
            return_value=("", ""),
        ) as open_dialog:
            page.choose_btn.click()

            self.assertIs(self.window.stack.currentWidget(), self.window.home)
            QApplication.processEvents()

        open_dialog.assert_called_once()
        self.assertEqual(open_dialog.call_args.args[1], "选择一张静态图片")

    def test_batch_mode_returns_home_and_uses_batch_add_entry(self):
        page = self._open_category()
        self.window.current_mode = "batch"
        page.set_mode("batch")

        with patch(
            "wallpaper_studio.app.QFileDialog.getOpenFileNames",
            return_value=([], ""),
        ) as open_dialog:
            page.choose_btn.click()

            self.assertIs(self.window.stack.currentWidget(), self.window.home)
            QApplication.processEvents()

        open_dialog.assert_called_once()
        self.assertEqual(open_dialog.call_args.args[1], "选择多张静态图片")

    def test_choose_entry_is_simple_and_translated(self):
        page = self._open_category()
        self.assertEqual(page.choose_btn.text(), "选择图片")
        self.assertEqual(page.choose_btn.toolTip(), "返回首页并打开图片选择窗口")

        i18n.set_language("en")
        page.retranslate()
        self.assertEqual(page.choose_btn.text(), "Choose image")
        self.assertEqual(page.choose_btn.toolTip(), "Return home and open the image picker")


if __name__ == "__main__":
    unittest.main()
