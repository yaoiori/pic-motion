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

from PySide6.QtWidgets import QApplication, QFrame, QLabel

from wallpaper_studio import i18n
from wallpaper_studio.app import MainWindow
from wallpaper_studio.catalog import VERSION

app = QApplication.instance() or QApplication([])


class FlowHintPlacementTests(unittest.TestCase):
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

    def test_version_is_at_least_v0310(self):
        version_tuple = tuple(int(part) for part in VERSION.split("."))
        self.assertGreaterEqual(version_tuple, (0, 3, 10))

    def test_flow_hint_is_small_black_text_under_next_button_in_single_card(self):
        home = self.window.home
        flow_label = home.flow_hint
        single_card = home.single_preview.parentWidget()

        self.assertEqual(flow_label.text(), "选择图片 → 预览效果 → 点击制作；多图可使用批量队列。")
        self.assertEqual(flow_label.objectName(), "FlowHintSmall")
        self.assertIn(flow_label, single_card.findChildren(QLabel))
        self.assertFalse(any(frame.objectName() == "FlowBar" for frame in home.findChildren(QFrame)))

        # 位于首页操作按钮行下方，而不是分类网格中。
        self.assertGreater(flow_label.y(), home.single_choose_btn.y())

    def test_flow_hint_translates_after_language_switch(self):
        with patch("wallpaper_studio.app.save_settings"):
            self.window._toggle_language()
            app.processEvents()
            self.window._refresh_layout_after_language()
            app.processEvents()

        self.assertEqual(i18n.language(), "en")
        self.assertEqual(
            self.window.home.flow_hint.text(),
            "Choose an image → preview effects → create. Use the batch queue for multiple images.",
        )
        self.assertTrue(self.window.home.flow_hint.isVisible())


if __name__ == "__main__":
    unittest.main(verbosity=2)
