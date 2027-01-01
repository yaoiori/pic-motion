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

from PySide6.QtWidgets import QApplication, QPushButton

from wallpaper_studio import i18n
from wallpaper_studio.app import MainWindow
from wallpaper_studio.store import DEFAULT_SETTINGS

app = QApplication.instance() or QApplication([])


class V087RemoveHomeEffectButtonTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.window = MainWindow({**DEFAULT_SETTINGS, "language": "zh"})
        self.window._migration_timer.stop()
        timer = getattr(self.window, "_font_coverage_timer", None)
        if timer is not None:
            timer.stop()
        self.window.show()
        app.processEvents()
        self.addCleanup(self.window.close)
        self.addCleanup(self._reset_language)

    def _reset_language(self):
        i18n.set_language("zh")

    def test_home_effect_shortcut_button_is_removed(self):
        home = self.window.home

        self.assertFalse(hasattr(home, "single_next_btn"))
        button_texts = [button.text() for button in home.findChildren(QPushButton)]
        self.assertNotIn("选择效果", button_texts)

        self.assertTrue(home.single_choose_btn.isVisible())
        self.assertTrue(home.single_remove_btn.isVisible())
        self.assertEqual(home.single_choose_btn.height(), home.single_remove_btn.height())

    def test_english_home_does_not_show_effect_shortcut_button(self):
        i18n.set_language("en")
        i18n.retranslate_tree(self.window.home)
        app.processEvents()

        button_texts = [
            button.text()
            for button in self.window.home.findChildren(QPushButton)
        ]
        self.assertNotIn("Effects", button_texts)

    def test_batch_continue_scroll_helper_remains_available(self):
        # 首页快捷按钮删除后，批量页“下一步：选择效果分类”仍复用滚动到分类区的内部方法。
        self.window._batch_continue_to_categories()
        app.processEvents()

        self.assertIs(self.window.stack.currentWidget(), self.window.home)
        self.assertEqual(self.window.home.mode, "batch")


if __name__ == "__main__":
    unittest.main()
