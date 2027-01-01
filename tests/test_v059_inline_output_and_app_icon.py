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

from PIL import Image
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication, QFrame

from wallpaper_studio import i18n
from wallpaper_studio.app import MainWindow, load_application_icon

app = QApplication.instance() or QApplication([])


class V059InlineOutputAndIconTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.window = MainWindow()
        self.window._migration_timer.stop()
        self.window.resize(1280, 720)
        self.window.show()
        app.processEvents()
        self.window.home.layout().activate()
        app.processEvents()

    def tearDown(self):
        self.window.queue.items.clear()
        self.window.close()
        app.processEvents()
        i18n.set_language("zh")

    def test_output_controls_move_into_right_settings_panel(self):
        home = self.window.home
        settings = home.output_settings
        preview = home.single_preview
        choose = home.single_choose_btn
        flow_hint = home.flow_hint

        self.assertEqual(settings.objectName(), "InlineSettings")
        self.assertTrue(home.single_card.isAncestorOf(settings))
        self.assertTrue(settings.isAncestorOf(home.output_edit))
        self.assertTrue(settings.isAncestorOf(home.output_btn))
        self.assertTrue(settings.isAncestorOf(home.radio_1080))
        self.assertTrue(settings.isAncestorOf(home.radio_720))
        self.assertIsNone(home.findChild(QFrame, "HLine"))

        settings_pos = settings.mapTo(self.window, QPoint(0, 0))
        preview_pos = preview.mapTo(self.window, QPoint(0, 0))
        choose_pos = choose.mapTo(self.window, QPoint(0, 0))
        hint_pos = flow_hint.mapTo(self.window, QPoint(0, 0))

        # 右侧设置面板与预览区左右分列，而不是继续占据首页顶部整行。
        self.assertGreater(settings_pos.x(), preview_pos.x() + preview.width() - 24)
        self.assertGreaterEqual(settings_pos.y(), choose_pos.y())
        self.assertLess(settings_pos.y(), preview_pos.y() + preview.height())
        self.assertGreater(settings_pos.y() + settings.height(), choose_pos.y() + choose.height())
        self.assertLess(settings_pos.y() + settings.height(), hint_pos.y() + flow_hint.height())
        self.assertGreaterEqual(home.output_edit.width(), 180)
        self.assertGreaterEqual(settings.width(), 320)

        home.set_output_dir(r"D:\tmp\pic-motion-output")
        self.assertEqual(home.output_dir_text(), r"D:\tmp\pic-motion-output")
        home.set_resolution("720p")
        self.assertEqual(home.selected_resolution(), "720p")
        home.set_resolution("1080p")
        self.assertEqual(home.selected_resolution(), "1080p")

    def test_english_mode_keeps_inline_controls_visible(self):
        with patch("wallpaper_studio.app.save_settings"):
            self.window._toggle_language()
            app.processEvents()
            self.window._refresh_layout_after_language()
            app.processEvents()

        home = self.window.home
        self.assertEqual(home.output_btn.text(), "Browse")
        self.assertEqual(home.radio_1080.text(), "1080p")
        self.assertEqual(home.radio_720.text(), "720p")
        self.assertTrue(home.output_settings.isVisible())
        self.assertGreaterEqual(home.output_edit.width(), 180)

    def test_application_icon_assets_and_window_icon_are_ready(self):
        png_path = ROOT / "assets" / "app-icon.png"
        ico_path = ROOT / "assets" / "app-icon.ico"
        self.assertTrue(png_path.is_file())
        self.assertTrue(ico_path.is_file())

        with Image.open(png_path) as png:
            self.assertEqual(png.size, (512, 512))
            self.assertEqual(png.mode, "RGBA")

        with Image.open(ico_path) as ico:
            self.assertEqual(ico.format, "ICO")
            self.assertTrue(
                {(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)}
                .issubset(set(ico.info.get("sizes", set())))
            )

        icon = load_application_icon()
        self.assertFalse(icon.isNull())
        self.assertFalse(self.window.windowIcon().isNull())
        self.assertGreater(icon.availableSizes()[0].width(), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
