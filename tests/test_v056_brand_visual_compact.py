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
from wallpaper_studio.app import STYLE_QSS, MainWindow
from wallpaper_studio.catalog import VERSION

app = QApplication.instance() or QApplication([])


class V056BrandVisualAndCompactTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.window = MainWindow()
        self.window._migration_timer.stop()

    def tearDown(self):
        self.window.queue.items.clear()
        self.window.close()
        app.processEvents()
        i18n.set_language("zh")

    def test_visible_brand_name_and_slogan_are_updated(self):
        home = self.window.home
        title = home.findChild(QLabel, "Title")

        self.assertEqual(title.text(), "图片动效")
        self.assertEqual(home.brand_en.text(), "pic-motion")
        self.assertEqual(home.slogan.text(), "让相册壁纸活跃起来")
        self.assertEqual(self.window.windowTitle(), f"图片动效 pic-motion v{VERSION}")

    def test_english_brand_and_slogan_are_translated(self):
        with patch("wallpaper_studio.app.save_settings"):
            self.window._toggle_language()

        self.assertEqual(i18n.language(), "en")
        self.assertEqual(self.window.windowTitle(), f"Pic-Motion v{VERSION}")
        self.assertEqual(self.window.home.slogan.text(), "Make Album Wallpapers Come Alive")
        self.assertEqual(self.window.home.findChild(QLabel, "Title").text(), "Pic-Motion")

    def test_category_page_opened_after_language_switch_is_fully_translated(self):
        with patch("wallpaper_studio.app.save_settings"):
            self.window._toggle_language()

        self.window.open_category("块状吸附还原")
        page = self.window.category_page
        self.assertEqual(page.title.text(), i18n.tr_category_title("块状吸附还原"))
        self.assertEqual(page.choose_btn.text(), i18n.tr("选择图片"))
        self.assertEqual(page.enqueue_btn.text(), i18n.tr("开始制作"))
        for widget in (page.title, page.choose_btn, page.enqueue_btn):
            self.assertFalse(any("\u4e00" <= char <= "\u9fff" for char in widget.text()))

        self.window._toggle_language()
        self.assertEqual(page.title.text(), "块状吸附")
        self.assertEqual(page.name_label.text(), "块状逐级吸附还原版")
        self.assertEqual(page.choose_btn.text(), "选择图片")
        self.assertEqual(page.enqueue_btn.text(), "开始制作")

    def test_desc_box_has_new_cyan_blue_surface_and_remains_compact(self):
        self.window.open_category("块状吸附还原")
        page = self.window.category_page
        box = page.info_box
        layout = box.layout()

        self.assertIn("QFrame#DescBox { background: qlineargradient", STYLE_QSS)
        self.assertIn("stop:0 #f0f9ff, stop:1 #ecfeff", STYLE_QSS)
        self.assertIn("border: 1px solid #bae6fd; border-left: 4px solid #06b6d4", STYLE_QSS)
        self.assertIn("QLabel#CategoryDesc { font-size: 16px;", STYLE_QSS)
        self.assertIn("QLabel#CategoryMeta { font-size: 13px;", STYLE_QSS)
        self.assertEqual(box.maximumHeight(), 56)
        self.assertEqual(layout.contentsMargins().top(), 6)
        self.assertEqual(layout.contentsMargins().bottom(), 6)
        self.assertEqual(layout.spacing(), 10)

    def test_category_palette_uses_macaron_gradients_and_recommended_is_first(self):
        home = self.window.home
        recommended_button = home.category_buttons[0][0]
        regular_buttons = [button for button, _category in home.category_buttons[1:]]

        self.assertEqual(len(regular_buttons), 6)
        for button in regular_buttons:
            style = button.styleSheet().lower()
            self.assertIn("qlineargradient", style)
            self.assertNotIn("#3730a3", style)
            self.assertNotIn("#f0fbff", style)

        recommended_style = recommended_button.styleSheet().lower()
        self.assertIn("#fb923c", recommended_style)
        self.assertIn("#ef4444", recommended_style)
        self.assertIn("font-size:19px", recommended_style)
        self.assertIn("font-weight:850", recommended_style)

    def test_home_and_category_layout_are_denser(self):
        home_margins = self.window.home.layout().contentsMargins()
        self.assertEqual(home_margins.left(), 18)
        self.assertEqual(home_margins.top(), 12)
        self.assertLessEqual(self.window.home.layout().spacing(), 9)

        self.window.open_category("块状吸附还原")
        category_margins = self.window.category_page.layout().contentsMargins()
        self.assertEqual(category_margins.left(), 14)
        self.assertEqual(category_margins.top(), 10)
        self.assertLessEqual(self.window.category_page.layout().spacing(), 8)

    def test_splash_asset_uses_new_brand_and_keeps_required_size(self):
        asset = ROOT / "assets" / "splash.bmp"
        generator = ROOT / "tools" / "generate_splash_asset.py"

        self.assertTrue(asset.is_file())
        self.assertGreater(asset.stat().st_size, 100_000)
        source = generator.read_text(encoding="utf-8")
        self.assertIn("图片动效", source)
        self.assertIn("pic-motion", source)
        self.assertIn("让相册壁纸活跃起来", source)

        from PIL import Image

        with Image.open(asset) as image:
            self.assertEqual(image.size, (960, 540))


if __name__ == "__main__":
    unittest.main()
