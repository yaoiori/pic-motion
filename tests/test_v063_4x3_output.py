# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import sys
import tempfile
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
from PySide6.QtWidgets import QApplication

from wallpaper_studio import i18n, legacy_worker
from unittest.mock import MagicMock, patch

from wallpaper_studio.app import MainWindow, find_aspect_mismatch_images
from wallpaper_studio.catalog import EFFECTS, RESOLUTIONS, resolution_label
from wallpaper_studio.image_fit import FIT_COVER
from wallpaper_studio.image_fit import is_safe_landscape_aspect

app = QApplication.instance() or QApplication([])


def legacy_ffmpeg_command(output: Path) -> list[str]:
    return [
        "ffmpeg", "-y", "-framerate", "30",
        "-i", "frame_%04d.png",
        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
        "-c:v", "libx264", "-preset", "medium",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
        str(output),
    ]


class V063FourByThreeTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.window = MainWindow()
        self.window._migration_timer.stop()
        self.window.queue._start_next = lambda: None
        app.processEvents()

    def tearDown(self):
        self.window.queue.items.clear()
        self.window.close()
        app.processEvents()
        i18n.set_language("zh")

    def test_resolution_catalog_and_labels(self):
        self.assertEqual(RESOLUTIONS["720p_4x3"]["width"], 960)
        self.assertEqual(RESOLUTIONS["720p_4x3"]["height"], 720)
        self.assertEqual(RESOLUTIONS["1080p_4x3"]["width"], 1440)
        self.assertEqual(RESOLUTIONS["1080p_4x3"]["height"], 1080)
        self.assertEqual(RESOLUTIONS["720p_4x3"]["aspect_ratio"], "4:3")
        self.assertEqual(resolution_label("720p"), "720p")
        self.assertEqual(resolution_label("720p_4x3"), "720p · 4:3")
        self.assertEqual(resolution_label("1080p_4x3"), "1080p · 4:3")

    def test_home_radio_combination_and_legacy_settings(self):
        home = self.window.home

        home.set_resolution("720p_4x3")
        self.assertEqual(home.selected_resolution(), "720p_4x3")
        self.assertTrue(home.radio_720.isChecked())
        self.assertTrue(home.radio_4x3.isChecked())
        self.assertFalse(home.radio_16x9.isChecked())
        self.assertIn("重新排布并铺满画面", home.flow_hint.text())
        self.assertNotIn("模糊补边", home.flow_hint.text().replace("不做模糊补边", ""))

        i18n.set_language("en")
        home.update_ratio_hint()
        self.assertIn("relaid out for the 4:3 canvas", home.flow_hint.text())
        self.assertIn("no blurred fill", home.flow_hint.text())
        i18n.set_language("zh")

        home.set_resolution("1080p_4x3")
        self.assertEqual(home.selected_resolution(), "1080p_4x3")
        self.assertTrue(home.radio_1080.isChecked())
        self.assertTrue(home.radio_4x3.isChecked())

        home.set_resolution("720p")
        self.assertEqual(home.selected_resolution(), "720p")
        self.assertTrue(home.radio_720.isChecked())
        self.assertTrue(home.radio_16x9.isChecked())
        self.assertIn("选择图片", home.flow_hint.text())

        home.set_resolution("unknown-old-key")
        self.assertEqual(home.selected_resolution(), "1080p")
        self.assertTrue(home.radio_1080.isChecked())
        self.assertTrue(home.radio_16x9.isChecked())

    def test_aspect_bounds_follow_16x9_engine_canvas(self):
        self.assertTrue(is_safe_landscape_aspect(1280, 960))
        self.assertTrue(is_safe_landscape_aspect(1600, 1200))
        self.assertTrue(is_safe_landscape_aspect(1280, 720))

        self.assertFalse(is_safe_landscape_aspect(1080, 1080))
        self.assertFalse(is_safe_landscape_aspect(1080, 1920))
        self.assertFalse(is_safe_landscape_aspect(2500, 1000))

    def test_find_mismatch_for_4x3_output_still_uses_16x9_engine(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)

            def make(name: str, width: int, height: int) -> str:
                image = QImage(width, height, QImage.Format_RGB32)
                image.fill(0xFF38BDF8)
                path = root / name
                self.assertTrue(image.save(str(path)))
                return str(path)

            common_4x3 = make("4x3.png", 1280, 960)
            common_16x9 = make("16x9.png", 1280, 720)
            square = make("square.png", 1080, 1080)
            ultra_wide = make("ultrawide.png", 2560, 1080)
            portrait = make("portrait.png", 1080, 1920)

            mismatch = find_aspect_mismatch_images(
                [common_4x3, common_16x9, square, ultra_wide, portrait]
            )
            names = {Path(item[0]).name for item in mismatch}
            self.assertEqual(names, {"square.png", "ultrawide.png", "portrait.png"})

    def test_4x3_dialog_explains_native_canvas_refit(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            image = QImage(1080, 1920, QImage.Format_RGB32)
            image.fill(0xFF38BDF8)
            image_path = root / "portrait.png"
            self.assertTrue(image.save(str(image_path)))

            with patch.object(self.window, "_inline_ask", return_value=FIT_COVER) as ask:
                result = self.window._confirm_aspect_ratio_images(
                    [str(image_path)],
                    "4:3",
                )

            self.assertEqual(result, FIT_COVER)
            message = ask.call_args.args[0]
            self.assertIn("暂不支持竖版、方形成品", message)
            self.assertIn("居中裁剪到 4:3 特效画布", message)
            self.assertIn("特效也会按该画幅重新排布并铺满画面", message)
            self.assertNotIn("模糊背景补边", message)

    def test_enqueue_4x3_passes_ratio_and_resolution_key(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            image = QImage(1280, 720, QImage.Format_RGB32)
            image.fill(0xFF38BDF8)
            image_path = root / "landscape.png"
            self.assertTrue(image.save(str(image_path)))

            home = self.window.home
            home.output_edit.setText(str(root / "output"))
            home.add_images([str(image_path)], "single")
            home.set_resolution("720p_4x3")

            with (
                patch.object(self.window, "_confirm_low_resolution_images", return_value=True),
                patch.object(self.window, "_confirm_aspect_ratio_images", return_value=FIT_COVER) as confirm,
                patch("wallpaper_studio.app.save_settings"),
            ):
                self.window.enqueue_effect(EFFECTS[0])

            confirm.assert_called_once()
            called_images, called_label = confirm.call_args.args
            self.assertEqual(
                [Path(path).resolve() for path in called_images],
                [image_path.resolve()],
            )
            self.assertEqual(called_label, "4:3")
            self.assertEqual(self.window.queue.items[0]["resolution"], "720p_4x3")
            self.assertEqual(self.window.queue.items[0]["fit_mode"], FIT_COVER)

    def test_engine_size_uses_native_4x3_canvas(self):
        target_720 = RESOLUTIONS["720p_4x3"]
        target_1080 = RESOLUTIONS["1080p_4x3"]

        self.assertEqual(
            legacy_worker.resolve_engine_size(target_720, "target", None),
            (960, 720, True),
        )
        self.assertEqual(
            legacy_worker.resolve_engine_size(target_1080, "target", None),
            (1440, 1080, True),
        )
        self.assertEqual(
            legacy_worker.resolve_engine_size(target_720, "native720", [1280, 720]),
            (960, 720, True),
        )
        self.assertEqual(
            legacy_worker.resolve_engine_size(RESOLUTIONS["720p"], "target", None),
            (1280, 720, False),
        )
        self.assertEqual(
            legacy_worker.resolve_engine_size(RESOLUTIONS["720p"], "native720", [1280, 720]),
            (1280, 720, False),
        )

    def test_4x3_rewriter_uses_plain_scale_when_engine_is_native(self):
        rewriter = legacy_worker.CommandRewriter(
            960, 720, 1100, False, source_w=960, source_h=720
        )
        self.assertFalse(rewriter.blur_fill)
        cmd = rewriter.rewrite(legacy_ffmpeg_command(Path("out.mp4")))
        text = " ".join(cmd)

        self.assertNotIn("-filter_complex", cmd)
        self.assertNotIn("gblur=sigma=22", text)
        self.assertIn("-vf", cmd)
        self.assertIn("scale=960:720:flags=lanczos", text)
        self.assertIn("-map", cmd)
        self.assertEqual(cmd[cmd.index("-map") + 1], "0:v:0")
        self.assertIn("-an", cmd)
        self.assertNotIn("anullsrc", text)
        self.assertNotIn("aac", text)

    def test_mismatched_engine_canvas_keeps_blur_fallback(self):
        rewriter = legacy_worker.CommandRewriter(
            960, 720, 1100, False, source_w=1280, source_h=720
        )
        self.assertTrue(rewriter.blur_fill)
        cmd = rewriter.rewrite(legacy_ffmpeg_command(Path("out.mp4")))
        text = " ".join(cmd)

        self.assertIn("-filter_complex", cmd)
        self.assertIn("split=2[base][foreground]", text)
        self.assertIn("gblur=sigma=22", text)
        self.assertIn("overlay=(W-w)/2:(H-h)/2", text)
        self.assertIn("-map", cmd)
        self.assertEqual(cmd[cmd.index("-map") + 1], "[outv]")
        self.assertIn("-an", cmd)
        self.assertNotIn("anullsrc", text)
        self.assertNotIn("aac", text)

    def test_force_4x3_dimensions_rewrites_half_resolution_buffer(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            script = Path(temp_dir) / "render_mist_five_fusion.py"
            script.write_text(
                "W, H = 1280, 720\n"
                "LW, LH = 640, 360  # low resolution\n",
                encoding="utf-8",
            )
            values = {key: Path(temp_dir) / key for key in (
                "input_dir", "prepared", "raw_out", "build_dir", "frames_dir",
                "qa_dir", "logs_dir", "result_json", "scripts_dir",
            )}

            legacy_worker.rewrite_script_paths(
                script, values,
                target_w=960, target_h=720,
                render_size="native720", native_size=[1280, 720],
                force_dimensions=True,
            )
            text = script.read_text(encoding="utf-8")
            self.assertIn("W, H = 960, 720", text)
            self.assertIn("LW, LH = 480, 360", text)

    def test_english_status_keeps_4x3_label(self):
        i18n.set_language("en")
        single = i18n.tr("已加入制作队列：Demo / 720p · 4:3")
        batch = i18n.tr("已加入 2 个批量任务：Demo / 1080p · 4:3")
        self.assertIn("Added to queue", single)
        self.assertIn("720p · 4:3", single)
        self.assertIn("Added 2 batch task(s)", batch)
        self.assertIn("1080p · 4:3", batch)


if __name__ == "__main__":
    unittest.main(verbosity=2)
