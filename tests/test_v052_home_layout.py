# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import sys
import tempfile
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

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QPushButton

from wallpaper_studio import i18n
from wallpaper_studio.app import MainWindow

app = QApplication.instance() or QApplication([])


class V052HomeLayoutTests(unittest.TestCase):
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

    def test_three_home_sections_are_merged_without_main_badge(self):
        home = self.window.home

        self.assertEqual(home.single_card.objectName(), "ModeCard")
        self.assertTrue(home.single_card.isAncestorOf(home.output_edit))
        self.assertTrue(home.single_card.isAncestorOf(home.single_preview))
        self.assertTrue(home.single_card.isAncestorOf(home.batch_entry_btn))
        self.assertIsNone(home.findChild(QFrame, "BatchEntry"))

        visible_texts = [
            label.text()
            for label in home.findChildren(QLabel)
            if label.isVisible()
        ]
        self.assertNotIn("主要界面", visible_texts)
        self.assertNotIn("附属功能", visible_texts)
        self.assertNotIn("单文件制作", visible_texts)

    def test_home_effect_shortcut_button_is_removed(self):
        home = self.window.home
        choose = home.single_choose_btn
        remove = home.single_remove_btn

        self.assertFalse(hasattr(home, "single_next_btn"))
        self.assertFalse(
            any(
                button.text() == "选择效果"
                for button in home.findChildren(QPushButton)
            )
        )

        choose_pos = choose.mapTo(self.window, QPoint(0, 0))
        remove_pos = remove.mapTo(self.window, QPoint(0, 0))
        self.assertGreater(remove_pos.x(), choose_pos.x() + choose.width() - 4)
        self.assertAlmostEqual(remove_pos.y(), choose_pos.y(), delta=2)
        self.assertEqual(choose.height(), remove.height())

    def test_image_preview_is_larger_and_flow_hint_is_one_merged_line(self):
        home = self.window.home

        self.assertGreaterEqual(home.single_preview.minimumWidth(), 460)
        self.assertGreaterEqual(home.single_preview.minimumHeight(), 340)
        self.assertGreaterEqual(home.single_preview.width(), 460)
        self.assertGreaterEqual(home.single_preview.height(), 340)
        self.assertEqual(
            home.flow_hint.text(),
            "选择图片 → 预览效果 → 点击制作；多图可使用批量队列。",
        )
        choose_btn = home.single_choose_btn
        self.assertGreater(
            home.flow_hint.mapTo(self.window, QPoint(0, 0)).y(),
            choose_btn.mapTo(self.window, QPoint(0, 0)).y()
            + choose_btn.height(),
        )

    def test_batch_entry_is_large_icon_button(self):
        home = self.window.home
        button = home.batch_entry_btn

        self.assertEqual(button.objectName(), "BatchIconButton")
        self.assertGreaterEqual(button.minimumHeight(), 90)
        self.assertFalse(button.icon().isNull())
        self.assertIn("批量队列", button.text())
        self.assertIn("多图逐张制作", button.text())

        button.click()
        app.processEvents()
        self.assertIs(self.window.stack.currentWidget(), self.window.batch_page)

    def test_selected_image_scales_to_large_preview(self):
        home = self.window.home
        with tempfile.TemporaryDirectory() as temp_dir:
            image_path = Path(temp_dir) / "preview.png"
            image = QImage(900, 520, QImage.Format_RGB32)
            image.fill(0xFF38BDF8)
            self.assertTrue(image.save(str(image_path)))

            home.single_path = str(image_path)
            home._update_single_preview()
            app.processEvents()

            self.assertFalse(home.single_preview.pixmap().isNull())
            self.assertLessEqual(home.single_preview.pixmap().width(), home.single_preview.width())
            self.assertLessEqual(home.single_preview.pixmap().height(), home.single_preview.height())
            self.assertGreater(home.single_preview.pixmap().width(), 400)

    def test_new_home_copy_translates_to_english(self):
        with patch("wallpaper_studio.app.save_settings"):
            self.window._toggle_language()
            app.processEvents()
            self.window._refresh_layout_after_language()
            app.processEvents()

        home = self.window.home
        self.assertEqual(i18n.language(), "en")
        self.assertFalse(
            any(
                button.text() == "Effects"
                for button in home.findChildren(QPushButton)
            )
        )
        self.assertEqual(home.batch_entry_btn.text(), "Batch queue\nRender multiple images")
        self.assertEqual(
            home.flow_hint.text(),
            "Choose an image → preview effects → create. Use the batch queue for multiple images.",
        )
        self.assertNotIn("主要界面", [label.text() for label in home.findChildren(QLabel)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
