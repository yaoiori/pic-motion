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

from PySide6.QtWidgets import QApplication, QLabel

from wallpaper_studio import i18n
from wallpaper_studio.app import (
    APP_FONT_FAMILIES,
    FONT_PROFILES,
    HomeTitleLabel,
    MainWindow,
    resolve_font_family,
    select_home_title_font_family,
    select_preferred_font_family,
)

app = QApplication.instance() or QApplication([])


class V058FontAndHomeTitleTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.window = MainWindow()
        self.window._migration_timer.stop()
        self.window.resize(1280, 720)
        self.window.show()
        app.processEvents()

    def tearDown(self):
        self.window.queue.items.clear()
        self.window.close()
        app.processEvents()
        i18n.set_language("zh")

    def test_misans_and_noto_removed_and_yahei_is_default(self):
        profile_ids = [profile["id"] for profile in FONT_PROFILES]
        self.assertNotIn("misans", profile_ids)
        self.assertNotIn("noto", profile_ids)
        self.assertIn("yahei", profile_ids)
        self.assertNotIn("MiSans", APP_FONT_FAMILIES)
        self.assertNotIn("Noto Sans CJK", APP_FONT_FAMILIES)
        self.assertEqual(APP_FONT_FAMILIES.count("Microsoft YaHei UI"), 1)
        self.assertNotIn("Microsoft YaHei", APP_FONT_FAMILIES)

        if sys.platform == "win32":
            self.assertEqual(select_preferred_font_family(), "Microsoft YaHei UI")
            self.assertEqual(resolve_font_family("auto"), "Microsoft YaHei UI")
            # 旧设置里保存过已移除字体时，安全回退到当前默认雅黑。
            self.assertEqual(resolve_font_family("misans"), "Microsoft YaHei UI")
            self.assertEqual(resolve_font_family("noto"), "Microsoft YaHei UI")

    def test_home_title_is_large_calligraphic_gradient_label(self):
        title = self.window.home.findChild(QLabel, "Title")

        self.assertIsInstance(title, HomeTitleLabel)
        self.assertIs(title, self.window.home.title)
        self.assertEqual(title.text(), "图片动效")
        # 全局 QSS 仍保留给其他页面标题；首页自绘标题随全局字号上调使用 46px 字体。
        self.assertEqual(title._title_font(title.text()).pixelSize(), 46)
        self.assertGreaterEqual(title.minimumHeight(), 52)
        self.assertGreater(title.sizeHint().width(), 150)
        self.assertIn(
            title._zh_family,
            {
                "KaiTi",
                "STKaiti",
                "FZXingKai-S04S",
                "STXingkai",
                "Microsoft YaHei UI",
            },
        )
        if sys.platform == "win32":
            self.assertEqual(title._zh_family, select_home_title_font_family())
            if (Path(r"C:\Windows\Fonts\simkai.ttf")).exists():
                self.assertEqual(title._zh_family, "KaiTi")

        pixmap = title.grab()
        self.assertFalse(pixmap.isNull())
        image = pixmap.toImage()
        self.assertGreater(image.width(), 0)
        self.assertGreater(image.height(), 0)

    def test_english_home_title_uses_smaller_bold_sans_font(self):
        with patch("wallpaper_studio.app.save_settings"):
            self.window._toggle_language()
            app.processEvents()

        title = self.window.home.findChild(QLabel, "Title")
        self.assertIsInstance(title, HomeTitleLabel)
        self.assertEqual(title.text(), "Pic-Motion")
        english_font = title._title_font(title.text())
        self.assertEqual(english_font.family(), "Microsoft YaHei UI")
        self.assertEqual(english_font.pixelSize(), 36)
        self.assertGreater(title.sizeHint().width(), 120)

        with patch("wallpaper_studio.app.save_settings"):
            self.window._toggle_language()
            app.processEvents()
        self.assertEqual(title.text(), "图片动效")


if __name__ == "__main__":
    unittest.main()
