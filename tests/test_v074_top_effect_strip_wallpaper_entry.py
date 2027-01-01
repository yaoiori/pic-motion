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

try:  # 兼容 python -m unittest discover -s tests 与 tests. 包路径两种方式
    from tests import _test_env  # noqa: F401
except ImportError:
    import _test_env  # noqa: F401

from PySide6.QtGui import QImage
from PySide6.QtMultimedia import QVideoFrame
from PySide6.QtWidgets import QApplication, QListView, QWidget

from wallpaper_studio import i18n
from wallpaper_studio.app import AspectRatioStage, MainWindow

app = QApplication.instance() or QApplication([])


class V074TopEffectStripAndWallpaperEntryTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.window = MainWindow()
        self.window._migration_timer.stop()
        self.window.open_category("块状吸附还原")
        self.page = self.window.category_page

    def tearDown(self):
        self.window.queue.items.clear()
        self.window.close()
        i18n.set_language("zh")

    def test_effect_selector_is_compact_horizontal_strip_above_preview(self):
        self.assertEqual(self.page.effect_list.flow(), QListView.LeftToRight)
        self.assertFalse(self.page.effect_list.isWrapping())
        self.assertLessEqual(self.page.effect_list.maximumHeight(), 76)
        self.assertGreaterEqual(self.page.effect_list.count(), 1)

        first_item = self.page.effect_list.item(0)
        row = self.page.effect_list.itemWidget(first_item)
        self.assertIsNotNone(row)
        self.assertEqual(first_item.sizeHint().width(), row.width())
        self.assertEqual(first_item.sizeHint().height(), row.height())
        self.assertFalse(hasattr(self.page, "preview_placeholder"))
        self.assertFalse(hasattr(self.page, "preview_host"))

    def test_preview_stage_fills_space_and_video_foreground_keeps_16_to_9(self):
        self.window.resize(1280, 860)
        self.window.show()
        app.processEvents()

        stage = self.page.preview_stage
        preview = self.page.preview
        self.assertEqual(preview.parentWidget(), stage)
        self.assertEqual(preview.geometry(), stage.rect())
        foreground = preview.video.foreground_rect()
        self.assertAlmostEqual(foreground.width() / foreground.height(), 16 / 9, delta=0.015)
        self.assertLessEqual(foreground.width(), stage.width())
        self.assertLessEqual(foreground.height(), stage.height())

        preview.video.set_frame(QVideoFrame(QImage(320, 180, QImage.Format_RGB32)))
        preview.video.grab()
        self.assertFalse(preview.video._frame_image.isNull())
        self.assertFalse(preview.video._ambient_pix.isNull())

        standalone_child = QWidget()
        standalone_stage = AspectRatioStage(standalone_child)
        standalone_stage.resize(700, 700)
        standalone_stage.show()
        app.processEvents()
        self.assertEqual(standalone_child.geometry(), standalone_stage.rect())
        standalone_stage.close()

    def test_bottom_bar_keeps_description_hidden_and_holds_playback_controls(self):
        self.assertEqual(self.page.info_box.maximumHeight(), 56)
        self.assertTrue(self.page.desc_label.text())
        self.assertTrue(self.page.meta_label.text())
        self.assertTrue(self.page.desc_label.isHidden())
        self.assertTrue(self.page.meta_label.isHidden())
        self.assertIsNone(self.page.desc_label.parentWidget())
        self.assertIs(self.page.name_label.parentWidget(), self.page.info_box)
        self.assertIs(self.page.enqueue_btn.parentWidget(), self.page.info_box)
        self.assertIs(self.page.random_btn.parentWidget(), self.page.info_box)
        self.assertIs(self.page.time_estimate_label.parentWidget(), self.page.info_box)
        self.assertIs(self.page.preview.play_pause_btn.parentWidget(), self.page.info_box)
        self.assertGreaterEqual(self.page.enqueue_btn.minimumHeight(), 40)
        self.assertGreaterEqual(self.page.enqueue_btn.minimumWidth(), 156)

    def test_wallpaper_material_menu_sits_between_tools_and_help(self):
        menu_titles = [menu.title() for menu in self.window.menu_bar.findChildren(type(self.window.wallpaper_menu))]
        self.assertIn("壁纸素材", menu_titles)
        actions = self.window.menu_bar.actions()
        titles = [action.text() for action in actions]
        self.assertEqual(titles.index("工具") + 1, titles.index("壁纸素材"))
        self.assertEqual(titles.index("壁纸素材") + 1, titles.index("帮助"))
        action_texts = [action.text() for action in self.window.wallpaper_menu.actions()]
        self.assertEqual(action_texts, ["查看更多壁纸", "打包下载"])

        self.window.wallpaper_view_action.trigger()
        self.assertIn("壁纸素材库", self.window.statusBar().currentMessage())

        self.window.wallpaper_download_action.trigger()
        self.assertIn("打包下载", self.window.statusBar().currentMessage())

    def test_wallpaper_entry_translates_to_english(self):
        self.window._toggle_language()
        self.assertEqual(self.window.wallpaper_menu.title(), "Wallpapers")
        action_texts = [action.text() for action in self.window.wallpaper_menu.actions()]
        self.assertEqual(action_texts, ["Browse more wallpapers", "Download pack"])


if __name__ == "__main__":
    unittest.main()
