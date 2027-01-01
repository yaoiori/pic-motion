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

from PySide6.QtWidgets import QApplication

from wallpaper_studio.app import (
    BUNDLED_FONT_DIR,
    MainWindow,
    available_font_profiles,
    bundled_font_path,
    configure_application_font,
    font_profile_available,
    get_font_profile,
    load_bundled_font,
    resolve_font_family,
)

app = QApplication.instance() or QApplication([])


class DouyinFontTests(unittest.TestCase):
    def test_bundled_font_assets_profile_and_license_exist(self):
        profile = get_font_profile("douyin")

        self.assertEqual(profile["id"], "douyin")
        self.assertEqual(profile["family"], "DouyinSans")
        self.assertEqual(profile["label_zh"], "抖音美好体")
        self.assertEqual(profile["label_en"], "Douyin Sans")
        self.assertTrue(font_profile_available(profile))

        font_path = bundled_font_path(profile)
        self.assertIsNotNone(font_path)
        assert font_path is not None
        self.assertTrue(font_path.is_file())
        self.assertGreater(font_path.stat().st_size, 1_000_000)
        self.assertTrue((BUNDLED_FONT_DIR / "DouyinSans" / "OFL.txt").is_file())
        self.assertIn(
            "douyin",
            [item["id"] for item in available_font_profiles()],
        )

    def test_bundled_font_loads_and_configures_application(self):
        profile = get_font_profile("douyin")

        families = load_bundled_font(profile)
        self.assertEqual(families, ["DouyinSans"])
        self.assertEqual(resolve_font_family("douyin"), "DouyinSans")

        # 用户要求恢复抖音候选；显式选择后启动配置也应使用该内置字体。
        settings = {"font_family": "douyin"}
        font = configure_application_font(app, settings)
        self.assertEqual(settings["font_family"], "douyin")
        self.assertEqual(font.families(), ["DouyinSans"])
        self.assertNotIn("font-family:", app.styleSheet())

    def test_auto_preference_defaults_to_yahei_after_v058(self):
        font = configure_application_font(app, {"font_family": "auto"})

        self.assertEqual(font.family(), "Microsoft YaHei UI")
        self.assertNotIn("font-family:", app.styleSheet())

    def test_font_selector_exposes_default_and_bundled_font(self):
        window = MainWindow()
        window._migration_timer.stop()
        self.addCleanup(window.close)
        self.addCleanup(configure_application_font, app, {"font_family": "auto"})
        app.processEvents()

        self.assertEqual(window.font_combo.itemData(0), "auto")
        self.assertEqual(window.font_combo.itemText(0), "默认字体")
        self.assertTrue(window.font_combo.isEnabled())
        self.assertGreaterEqual(window.font_combo.findData("douyin"), 0)
        self.assertEqual(window.font_combo.findData("yahei"), -1)
        self.assertEqual(window.settings["font_family"], "auto")

    def test_packaging_spec_includes_bundled_font_directory(self):
        spec = (ROOT / "WallpaperMotionStudio.spec").read_text(encoding="utf-8")
        self.assertIn('"assets" / "fonts"', spec)


if __name__ == "__main__":
    unittest.main()
