# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from PySide6.QtWidgets import QApplication

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:  # 兼容 python -m unittest discover -s tests 与 tests. 包路径两种方式
    from tests import _test_env  # noqa: F401
except ImportError:
    import _test_env  # noqa: F401

from wallpaper_studio import app as app_module
from wallpaper_studio import i18n, native_splash
from wallpaper_studio.app import MainWindow

app = QApplication.instance() or QApplication([])


class NativeSplashAssetTests(unittest.TestCase):
    def test_splash_bitmap_exists_and_has_expected_size(self):
        asset = ROOT / "assets" / "splash.bmp"
        self.assertTrue(asset.is_file())
        self.assertGreater(asset.stat().st_size, 100_000)

        from PIL import Image

        with Image.open(asset) as image:
            self.assertEqual(image.format, "BMP")
            self.assertEqual(image.size, (960, 540))

    def test_show_splash_degrades_to_none_off_windows(self):
        with patch.object(native_splash.sys, "platform", "linux"):
            self.assertIsNone(native_splash.show_splash())

    def test_bring_window_to_front_validates_input(self):
        self.assertFalse(native_splash.bring_window_to_front(None))
        self.assertFalse(native_splash.bring_window_to_front(0))
        with patch.object(native_splash.sys, "platform", "linux"):
            self.assertFalse(native_splash.bring_window_to_front(12345))


class HomeBatchWidgetsLazyTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.window = MainWindow()
        self.window._migration_timer.stop()

    def tearDown(self):
        self.window.queue.items.clear()
        self.window.close()
        app.processEvents()

    def test_batch_widgets_are_created_only_when_batch_page_opens(self):
        home = self.window.home
        self.assertIsNone(home.batch_card)
        self.assertIsNone(home.batch_list)
        self.assertIsNone(home.add_btn)

        page = self.window.batch_page

        self.assertIsNotNone(home.batch_card)
        self.assertIsNotNone(home.batch_list)
        self.assertIs(page.batch_card, home.batch_card)
        self.assertIs(home.image_list, home.batch_list)


class MainStartupSplashLifecycleTests(unittest.TestCase):
    def test_main_closes_splash_after_main_window_is_shown(self):
        splash = MagicMock()
        fake_app = MagicMock()
        fake_window = MagicMock()

        with patch.object(app_module, "QApplication", return_value=fake_app), \
             patch.object(app_module, "MainWindow", return_value=fake_window), \
             patch.object(app_module, "bring_window_to_front"), \
             patch.object(app_module, "install_crash_logging"), \
             patch.object(app_module, "load_settings", return_value={}), \
             patch.object(app_module.i18n, "install_i18n"), \
             patch.object(app_module.i18n, "set_language"):
            fake_app.exec.return_value = 0
            result = app_module.main(splash)

        self.assertEqual(result, 0)
        fake_window.show.assert_called_once_with()
        fake_app.processEvents.assert_called()
        splash.close.assert_called_once_with()

    def test_entry_shows_native_splash_before_importing_qt_app(self):
        entry = (ROOT / "wallpaper_studio" / "__main__.py").read_text(encoding="utf-8")
        splash_pos = entry.index("show_splash()")
        app_import_pos = entry.index("from .app import main")
        self.assertLess(splash_pos, app_import_pos)
        self.assertIn("if len(sys.argv) == 1", entry)

    def test_packaged_entry_and_spec_include_splash(self):
        entry = (ROOT / "main.py").read_text(encoding="utf-8")
        splash_pos = entry.index("show_splash()")
        app_import_pos = entry.index("from wallpaper_studio.app import main")
        self.assertLess(splash_pos, app_import_pos)
        self.assertIn("main(splash)", entry)

        spec = (ROOT / "WallpaperMotionStudio.spec").read_text(encoding="utf-8")
        self.assertIn('"assets" / "splash.bmp"', spec)
        self.assertIn('"assets" / "app-icon.ico"', spec)


if __name__ == "__main__":
    unittest.main()
