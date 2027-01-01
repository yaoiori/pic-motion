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

from PIL import Image
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from wallpaper_studio import i18n
from wallpaper_studio.app import (
    MainWindow,
    find_aspect_mismatch_images,
    format_aspect_details,
    read_image_dimensions,
)
from wallpaper_studio.catalog import EFFECTS
from wallpaper_studio.cli import build_cli_job
from wallpaper_studio.image_fit import (
    FIT_CONTAIN_BLUR,
    FIT_COVER,
    format_aspect_ratio,
    is_safe_landscape_aspect,
    normalize_fit_mode,
)
from wallpaper_studio.legacy_worker import prepare_canvas
from wallpaper_studio.tasks import TaskQueue

app = QApplication.instance() or QApplication([])


class V061AspectRatioFitTests(unittest.TestCase):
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

    def test_safe_landscape_ratios_and_unsafe_portrait_square(self):
        # 常见横屏比例自动 cover，包括 4:3、3:2、16:10、16:9、21:9 和 2.35:1。
        self.assertTrue(is_safe_landscape_aspect(1920, 1080))
        self.assertTrue(is_safe_landscape_aspect(1280, 720))
        self.assertTrue(is_safe_landscape_aspect(1600, 1000))
        self.assertTrue(is_safe_landscape_aspect(1950, 1000))
        self.assertTrue(is_safe_landscape_aspect(1280, 960))
        self.assertTrue(is_safe_landscape_aspect(1500, 1000))
        self.assertTrue(is_safe_landscape_aspect(2520, 1080))
        self.assertTrue(is_safe_landscape_aspect(2350, 1000))
        self.assertTrue(is_safe_landscape_aspect(1300, 1000))

        self.assertFalse(is_safe_landscape_aspect(1080, 1920))
        self.assertFalse(is_safe_landscape_aspect(1080, 1080))
        self.assertFalse(is_safe_landscape_aspect(1200, 1000))
        self.assertFalse(is_safe_landscape_aspect(1299, 1000))
        self.assertFalse(is_safe_landscape_aspect(2560, 1080))
        self.assertFalse(is_safe_landscape_aspect(2351, 1000))

    def test_ratio_label_and_details(self):
        self.assertEqual(format_aspect_ratio(1080, 1920), "9:16")
        self.assertEqual(format_aspect_ratio(1920, 1080), "16:9")
        details = format_aspect_details([(r"C:\pictures\portrait.png", 1080, 1920)])
        self.assertIn("portrait.png", details)
        self.assertIn("1080x1920", details)
        self.assertIn("9:16", details)

    def test_normalize_fit_mode_defaults_to_cover(self):
        self.assertEqual(normalize_fit_mode(FIT_COVER), FIT_COVER)
        self.assertEqual(normalize_fit_mode(FIT_CONTAIN_BLUR), FIT_CONTAIN_BLUR)
        self.assertEqual(normalize_fit_mode("unknown"), FIT_COVER)
        self.assertEqual(normalize_fit_mode(None), FIT_COVER)

    def test_find_mismatch_images_skips_unreadable_files(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            landscape = self._make_image(root, 1280, 720, "landscape.png")
            portrait = self._make_image(root, 1080, 1920, "portrait.png")
            broken = root / "broken.png"
            broken.write_bytes(b"not an image")

            mismatch = find_aspect_mismatch_images(
                [str(landscape), str(portrait), str(broken)]
            )
            self.assertEqual([Path(item[0]).name for item in mismatch], ["portrait.png"])
            self.assertEqual(mismatch[0][1:], (1080, 1920))

    def test_exif_orientation_is_used_for_phone_photos(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "phone-photo.jpg"
            image = Image.new("RGB", (4032, 3024), (147, 197, 253))
            exif = image.getexif()
            exif[274] = 6  # 存储为横像素，显示为竖屏
            image.save(path, exif=exif)

            self.assertEqual(read_image_dimensions(path), (3024, 4032))
            mismatch = find_aspect_mismatch_images([str(path)])
            self.assertEqual(len(mismatch), 1)
            self.assertEqual(mismatch[0][1:], (3024, 4032))

    def test_cover_canvas_fills_without_blurred_side_fill(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / "portrait-bands.png"
            image = Image.new("RGB", (100, 200), (255, 0, 0))
            pixels = image.load()
            for y in range(70, 130):
                for x in range(100):
                    pixels[x, y] = (0, 220, 0)
            for y in range(130, 200):
                for x in range(100):
                    pixels[x, y] = (0, 0, 255)
            image.save(source)
            target = root / "prepared-cover.png"

            prepare_canvas(source, 160, 90, target, FIT_COVER)

            with Image.open(target) as rendered:
                self.assertEqual(rendered.size, (160, 90))
                self.assertEqual(rendered.getpixel((80, 45)), (0, 220, 0))

    def test_blur_canvas_still_supports_full_image_mode(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / "portrait.png"
            Image.new("RGB", (100, 200), (255, 0, 0)).save(source)
            target = root / "prepared-blur.png"

            prepare_canvas(source, 160, 90, target, FIT_CONTAIN_BLUR)

            with Image.open(target) as rendered:
                self.assertEqual(rendered.size, (160, 90))

    def test_safe_image_uses_cover_without_dialog(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            image = self._make_image(root, 1280, 720, "landscape.png")
            self.window.home.output_edit.setText(str(root / "output"))
            self.window.home.add_images([str(image)], "single")

            with (
                patch.object(self.window, "_confirm_low_resolution_images", return_value=True),
                patch.object(self.window, "_confirm_aspect_ratio_images") as aspect,
                patch("wallpaper_studio.app.save_settings"),
            ):
                aspect.return_value = FIT_COVER
                self.window.enqueue_effect(EFFECTS[0])

            aspect.assert_called_once()
            self.assertEqual(self.window.queue.items[0]["fit_mode"], FIT_COVER)

    def test_portrait_dialog_cover_choice_propagates_to_queue(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            image = self._make_image(root, 1080, 1920, "portrait.png")
            self.window.home.output_edit.setText(str(root / "output"))
            self.window.home.add_images([str(image)], "single")

            with (
                patch.object(self.window, "_confirm_low_resolution_images", return_value=True),
                patch.object(self.window, "_confirm_aspect_ratio_images", return_value=FIT_COVER),
                patch("wallpaper_studio.app.save_settings"),
            ):
                self.window.enqueue_effect(EFFECTS[0])

            self.assertEqual(len(self.window.queue.items), 1)
            self.assertEqual(self.window.queue.items[0]["fit_mode"], FIT_COVER)

    def test_common_landscape_images_are_not_reported_as_mismatch(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            images = [
                self._make_image(root, 1280, 960, "4x3.png"),
                self._make_image(root, 1500, 1000, "3x2.png"),
                self._make_image(root, 2520, 1080, "21x9.png"),
            ]

            mismatch = find_aspect_mismatch_images([str(path) for path in images])

            self.assertEqual(mismatch, [])

    def test_cancel_aspect_choice_does_not_enqueue_and_returns_home(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            image = self._make_image(root, 1080, 1920, "portrait.png")
            self.window.home.output_edit.setText(str(root / "output"))
            self.window.home.add_images([str(image)], "single")

            with (
                patch.object(self.window, "_confirm_low_resolution_images", return_value=True),
                patch.object(self.window, "_confirm_aspect_ratio_images", return_value=None),
                patch("wallpaper_studio.app.save_settings"),
            ):
                self.window.enqueue_effect(EFFECTS[0])

            self.assertEqual(len(self.window.queue.items), 0)
            self.assertIs(self.window.stack.currentWidget(), self.window.home)
            self.assertIn("常规横图", self.window.statusBar().currentMessage())

    def test_aspect_inline_choice_mapping_and_defaults(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            image = self._make_image(Path(temp_dir), 1080, 1920, "portrait.png")
            replace_label = i18n.tr("更换图片")
            continue_label = i18n.tr("按推荐继续")

            for chosen, expected in [(None, None), (FIT_COVER, FIT_COVER)]:
                with patch.object(self.window, "_inline_ask", return_value=chosen) as ask:
                    result = self.window._confirm_aspect_ratio_images([str(image)])
                self.assertEqual(result, expected)
                choices = ask.call_args.args[1]
                self.assertEqual([item[0] for item in choices], [continue_label, replace_label])
                self.assertEqual(ask.call_args.kwargs["default"], FIT_COVER)

            with patch.object(self.window, "_inline_ask", return_value=FIT_COVER) as ask:
                self.window._confirm_aspect_ratio_images([str(image)])
            self.assertEqual(ask.call_args.kwargs["title"], "图片比例非常规，是否更换？")

    def test_queue_passes_fit_mode_to_render_task(self):
        queue = TaskQueue()
        queue.items.append({
            "job_id": "job-1",
            "image": "portrait.png",
            "effect": EFFECTS[0],
            "resolution": "720p",
            "output_dir": ".",
            "keep_temp": False,
            "fit_mode": FIT_CONTAIN_BLUR,
            "status": "等待中",
        })

        with patch("wallpaper_studio.tasks.RenderTask") as render_task:
            queue._start_next()

        _, kwargs = render_task.call_args
        self.assertEqual(kwargs["fit_mode"], FIT_CONTAIN_BLUR)

    def test_cli_job_contains_normalized_fit_mode(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            image = self._make_image(Path(temp_dir), 1080, 1920, "portrait.png")
            job, _ = build_cli_job(image, EFFECTS[0], "720p", "unknown")
            self.assertEqual(job["fit_mode"], FIT_COVER)

            job, _ = build_cli_job(image, EFFECTS[0], "720p", FIT_CONTAIN_BLUR)
            self.assertEqual(job["fit_mode"], FIT_CONTAIN_BLUR)

    def test_english_dialog_text_is_translated(self):
        i18n.set_language("en")
        title = i18n.tr("图片比例非常规，是否更换？")
        template = (
            "检测到以下图片比例非常规。\n\n"
            "v0.5 暂不支持竖版、方形成品，当前仅支持 16:9 与 4:3 横版输出。"
            "选择“按推荐继续”后，会先将图片居中裁剪到 {ratio} 特效画布，"
            "特效也会按该画幅重新排布并铺满画面；"
            "竖屏、方形或其他非常规比例都按居中裁切处理，可能裁掉较多主体。\n\n"
            "选择“更换图片”将取消本次制作，你可以换用常规横图后重新开始。\n\n"
            "以下图片："
        )
        body = i18n.tr(template).format(ratio="16:9")
        self.assertEqual(title, "Unusual image ratio. Replace the image?")
        self.assertIn("does not support portrait or square outputs", body)
        self.assertIn("center-cropped to the 16:9 effect canvas", body)
        self.assertIn("effect will be relaid out for that ratio", body)
        self.assertIn("other unusual ratios use center cropping", body)
        self.assertIn("Replace image", body)
        self.assertEqual(i18n.tr("更换图片"), "Replace image")
        self.assertEqual(
            i18n.tr("按推荐继续"),
            "Continue with recommended",
        )
        self.assertIn("normal landscape image", i18n.tr("已取消制作，请更换为常规横图后再试。"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
