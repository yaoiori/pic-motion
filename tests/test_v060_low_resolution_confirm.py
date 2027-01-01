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

from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from wallpaper_studio import i18n
from wallpaper_studio.app import (
    MainWindow,
    find_low_resolution_images,
    format_low_resolution_details,
)
from wallpaper_studio.catalog import EFFECTS

app = QApplication.instance() or QApplication([])


class V060LowResolutionConfirmTests(unittest.TestCase):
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

    def test_threshold_is_below_512_on_either_side(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            exact = self._make_image(root, 512, 512, "exact.png")
            narrow = self._make_image(root, 511, 512, "narrow.png")
            short = self._make_image(root, 512, 511, "short.png")
            small = self._make_image(root, 320, 240, "small.png")

            self.assertEqual(find_low_resolution_images([str(exact)]), [])
            low = find_low_resolution_images([str(narrow), str(short), str(small)])
            self.assertEqual(
                [Path(item[0]).name for item in low],
                ["narrow.png", "short.png", "small.png"],
            )
            self.assertEqual([(width, height) for _, width, height in low], [(511, 512), (512, 511), (320, 240)])

    def test_details_include_file_name_and_dimensions(self):
        details = format_low_resolution_details([
            (r"C:\pictures\old.png", 320, 240),
        ])
        self.assertIn("old.png", details)
        self.assertIn("320x240", details)

    def test_unreadable_image_is_not_misclassified_as_low_resolution(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            bad_image = Path(temp_dir) / "broken.png"
            bad_image.write_bytes(b"not a real image")
            self.assertEqual(find_low_resolution_images([str(bad_image)]), [])

    def test_cancel_low_resolution_task_does_not_enqueue_and_returns_home(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            image = self._make_image(root, 320, 240, "low.png")
            output = root / "output"
            self.window.home.output_edit.setText(str(output))
            self.window.home.add_images([str(image)], "single")

            with (
                patch.object(self.window, "_inline_ask", return_value=False) as ask,
                patch("wallpaper_studio.app.save_settings"),
            ):
                self.window.enqueue_effect(EFFECTS[0])

            ask.assert_called_once()
            message = ask.call_args.args[0]
            self.assertIn("检查到图片分辨率不足 720p，视频效果有限", message)
            self.assertIn("是否还需要进行任务", message)
            self.assertEqual(len(self.window.queue.items), 0)
            self.assertIs(self.window.stack.currentWidget(), self.window.home)
            self.assertIn("已取消制作", self.window.statusBar().currentMessage())

    def test_confirm_low_resolution_task_continues_normal_queue(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            image = self._make_image(root, 320, 240, "low.png")
            output = root / "output"
            self.window.home.output_edit.setText(str(output))
            self.window.home.add_images([str(image)], "single")

            with (
                patch.object(self.window, "_inline_ask", return_value=True) as ask,
                patch.object(self.window, "_confirm_batch_canvas_ratio", return_value="1080p"),
                patch.object(self.window, "_confirm_aspect_ratio_images", return_value="cover"),
                patch("wallpaper_studio.app.save_settings"),
            ):
                self.window.enqueue_effect(EFFECTS[0])

            ask.assert_called_once()
            self.assertEqual(len(self.window.queue.items), 1)
            self.assertEqual(self.window.queue.items[0]["image"], str(image.resolve()))

    def test_batch_low_resolution_images_show_one_confirmation(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            images = [
                self._make_image(root, 320, 240, "one.png"),
                self._make_image(root, 480, 360, "two.png"),
            ]
            output = root / "output"
            self.window.home.output_edit.setText(str(output))
            self.window.home.add_images([str(path) for path in images], "batch")

            with (
                patch.object(self.window, "_inline_ask", return_value=True) as ask,
                patch.object(self.window, "_confirm_batch_canvas_ratio", return_value="1080p"),
                patch.object(self.window, "_confirm_aspect_ratio_images", return_value="cover"),
                patch("wallpaper_studio.app.save_settings"),
            ):
                self.window.enqueue_effect(EFFECTS[0])

            ask.assert_called_once()
            self.assertEqual(len(self.window.queue.items), 2)
            self.assertIn("one.png", ask.call_args.args[0])
            self.assertIn("two.png", ask.call_args.args[0])

    def test_512p_image_does_not_show_warning(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            image = self._make_image(root, 512, 512, "exact.png")
            output = root / "output"
            self.window.home.output_edit.setText(str(output))
            self.window.home.add_images([str(image)], "single")

            with (
                patch.object(self.window, "_inline_ask") as ask,
                patch.object(self.window, "_confirm_aspect_ratio_images", return_value="cover"),
                patch("wallpaper_studio.app.save_settings"),
            ):
                self.window.enqueue_effect(EFFECTS[0])

            ask.assert_not_called()
            self.assertEqual(len(self.window.queue.items), 1)

    def test_english_warning_is_translated(self):
        i18n.set_language("en")
        title = i18n.tr("图片分辨率较低")
        message = i18n.tr("检查到图片分辨率不足 720p，视频效果有限。\n是否还需要进行任务？")
        canceled = i18n.tr("已取消制作，请更换为更清晰的图片。")

        self.assertEqual(title, "Low image resolution")
        self.assertIn("below 720p", message)
        self.assertIn("Do you want to continue the task?", message)
        self.assertIn("Rendering canceled", canceled)


if __name__ == "__main__":
    unittest.main(verbosity=2)
