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

try:
    from tests import _test_env  # noqa: F401
except ImportError:
    import _test_env  # noqa: F401

from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from wallpaper_studio import i18n
from wallpaper_studio.app import (
    MainWindow,
    StartupOverlay,
    read_image_dimensions,
)
from wallpaper_studio.catalog import EFFECTS

app = QApplication.instance() or QApplication([])


class V070FeedbackAndStartupTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.window = MainWindow()
        self.window._migration_timer.stop()
        self.window.queue._start_next = lambda: None

    def tearDown(self):
        self.window.queue.items.clear()
        self.window.close()
        app.processEvents()
        i18n.set_language("zh")

    def _make_image(self, directory: Path, width: int, height: int, name: str) -> Path:
        image = QImage(width, height, QImage.Format_RGB32)
        image.fill(0xFF38BDF8)
        path = directory / name
        self.assertTrue(image.save(str(path)))
        return path

    def test_choose_image_has_16_9_recommendation_hint(self):
        hint = self.window.home.ratio_hint_label
        self.assertEqual(hint.text(), "（建议图片 16:9）")
        self.assertIs(hint.parentWidget(), self.window.home.single_choose_btn.parentWidget())

        with patch("wallpaper_studio.app.save_settings"):
            self.window._toggle_language()
        app.processEvents()
        self.assertEqual(i18n.language(), "en")
        self.assertEqual(hint.text(), "(16:9 recommended)")

    def test_queue_page_has_working_back_home_button(self):
        page = self.window._ensure_queue_page()
        self.window._show_queue_page()
        app.processEvents()
        self.assertIs(self.window.stack.currentWidget(), page)
        self.assertEqual(page.back_btn.text(), "← 返回首页")

        page.back_btn.click()
        app.processEvents()
        self.assertIs(self.window.stack.currentWidget(), self.window.home)

        with patch("wallpaper_studio.app.save_settings"):
            self.window._toggle_language()
        app.processEvents()
        self.assertEqual(page.back_btn.text(), "← Back to home")

    def test_image_dimensions_are_cached_for_one_enqueue(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            image = self._make_image(Path(temp_dir), 640, 480, "cached.png")

            with patch(
                "wallpaper_studio.app.read_image_dimensions",
                wraps=read_image_dimensions,
            ) as read_dimensions:
                first = self.window.get_image_dimensions(image)
                second = self.window.get_image_dimensions(image)
                records = self.window.get_image_dimension_records([str(image)])

            self.assertEqual(first, (640, 480))
            self.assertEqual(second, (640, 480))
            self.assertEqual(records, [(str(image), 640, 480)])
            self.assertEqual(read_dimensions.call_count, 1)

    def test_enqueue_shows_and_closes_startup_overlay(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            image = self._make_image(root, 320, 240, "low.png")
            output = root / "output"
            self.window.home.output_edit.setText(str(output))
            self.window.home.add_images([str(image)], "single")

            with (
                patch.object(self.window, "_confirm_low_resolution_images", return_value=True),
                patch.object(self.window, "_confirm_batch_canvas_ratio", return_value="1080p"),
                patch.object(self.window, "_confirm_aspect_ratio_images", return_value="cover"),
                patch.object(self.window, "get_image_dimension_records", wraps=self.window.get_image_dimension_records) as records_spy,
                patch.object(self.window.queue, "enqueue") as enqueue,
                patch.object(self.window, "_show_queue_page"),
                patch("wallpaper_studio.app.save_settings"),
            ):
                self.window.enqueue_effect(EFFECTS[0])

            records_spy.assert_called_once_with(self.window.home.image_paths())
            enqueue.assert_called_once()
            self.assertIsNone(self.window._startup_overlay)
            self.assertFalse(self.window._enqueue_in_progress)

    def test_startup_overlay_displays_stage(self):
        self.window.show()
        app.processEvents()
        overlay = StartupOverlay(self.window)
        try:
            overlay.show_for(self.window, "正在检查图片尺寸与画幅…")
            app.processEvents()
            self.assertTrue(overlay.isVisible())
            self.assertEqual(overlay.stage_label.text(), "正在检查图片尺寸与画幅…")
        finally:
            overlay.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
