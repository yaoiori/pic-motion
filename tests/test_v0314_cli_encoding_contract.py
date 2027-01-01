# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from tests import _test_env  # noqa: F401
except ImportError:
    import _test_env  # noqa: F401

from PySide6.QtWidgets import QApplication, QLabel

from wallpaper_studio import cli, i18n, legacy_worker
from wallpaper_studio.app import HomePage
from wallpaper_studio.catalog import EFFECTS, RESOLUTIONS, VERSION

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


class CliCatalogEntryTests(unittest.TestCase):
    def test_cli_uses_catalog_effect_and_shared_worker(self):
        effect_id = EFFECTS[0]["id"]
        with tempfile.TemporaryDirectory() as temp_dir:
            tmp = Path(temp_dir)
            image = tmp / "sample.png"
            image.write_bytes(b"not-a-real-image-but-worker-is-mocked")
            output_dir = tmp / "output"
            jobs_root = tmp / "jobs"

            def fake_run_job(job):
                self.assertEqual(job["effect"]["id"], effect_id)
                self.assertEqual(job["resolution"]["width"], 1280)
                final_video = Path(job["work_dir"]) / "final.mp4"
                final_video.write_bytes(b"fake-mp4")
                return {"effect_id": effect_id, "video": {"codec": "hevc"}}

            with mock.patch.object(cli, "jobs_dir", return_value=jobs_root), \
                    mock.patch.object(legacy_worker, "run_job", side_effect=fake_run_job):
                rc = cli.main([
                    "--image", str(image),
                    "--effect", effect_id,
                    "--resolution", "720p",
                    "--output-dir", str(output_dir),
                ])

            self.assertEqual(rc, 0)
            outputs = list(output_dir.glob("*.mp4"))
            self.assertEqual(len(outputs), 1)
            self.assertIn(effect_id, outputs[0].name)
            job_files = list(jobs_root.glob("*/work/job.json"))
            self.assertEqual(len(job_files), 1)
            saved_job = json.loads(job_files[0].read_text(encoding="utf-8"))
            self.assertEqual(saved_job["effect"]["id"], effect_id)
            self.assertEqual(saved_job["version"], VERSION)

    def test_legacy_preset_alias_maps_to_catalog(self):
        effect = cli.resolve_effect(preset="particle-arc-assemble")
        self.assertEqual(effect["id"], "arc-pixel-assemble")

    def test_unknown_old_preset_does_not_approximate(self):
        with self.assertRaises(ValueError):
            cli.resolve_effect(preset="block-assemble-b")

    def test_retired_block_strengthened_effect_is_unavailable(self):
        self.assertFalse(any(item["id"] == "block-strengthened-a" for item in EFFECTS))
        with self.assertRaises(ValueError):
            cli.resolve_effect(effect_id="block-strengthened-a")
        with self.assertRaises(ValueError):
            cli.resolve_effect(preset="block-assemble-a")


class EncodingContractTests(unittest.TestCase):
    def test_nvenc_command_removes_silent_audio_and_old_aac(self):
        rewriter = legacy_worker.CommandRewriter(1280, 720, 1000, True)
        cmd = rewriter.rewrite(legacy_ffmpeg_command(Path("out.mp4")))
        text = " ".join(cmd)

        self.assertIn("-an", cmd)
        self.assertNotIn("anullsrc", text)
        self.assertNotIn("aac", text)
        self.assertNotIn("-c:a", cmd)
        self.assertIn("hevc_nvenc", cmd)
        self.assertIn("hvc1", cmd)

    def test_software_encoder_fallback_uses_libx265(self):
        rewriter = legacy_worker.CommandRewriter(1280, 720, 1000, False)
        cmd = rewriter.rewrite(legacy_ffmpeg_command(Path("out.mp4")))

        self.assertIn("-an", cmd)
        self.assertIn("libx265", cmd)
        self.assertNotIn("hevc_nvenc", cmd)
        self.assertIn("hvc1", cmd)

    def test_final_gate_rejects_audio_stream(self):
        probe = {
            "streams": [
                {"codec_type": "video", "codec_name": "hevc", "codec_tag_string": "hvc1"},
                {"codec_type": "audio", "codec_name": "aac"},
            ],
            "format": {"duration": "8.0", "bit_rate": "1500000"},
        }
        with mock.patch.object(legacy_worker, "real_probe", return_value=probe):
            with self.assertRaisesRegex(RuntimeError, "不应包含音轨"):
                legacy_worker.final_gate(
                    Path("unused.mp4"),
                    {"duration": 8},
                    RESOLUTIONS["720p"],
                )


class ProductNamingTests(unittest.TestCase):
    def test_slogan_and_descriptor_have_english_translations(self):
        old_language = i18n.language()
        i18n.set_language("en")
        try:
            self.assertEqual(i18n.tr("让相册壁纸活跃起来"), "Make Album Wallpapers Come Alive")
            self.assertEqual(i18n.tr("图片动效"), "Pic-Motion")
            english_subtitle = i18n.tr(
                "图片动效化与视频壁纸生成工具｜先选择一张图片，再挑选效果并预览；多张图片可进入批量制作。"
            )
            self.assertIn("Image motion and video wallpaper maker", english_subtitle)
        finally:
            i18n.set_language(old_language)

    def test_home_shows_descriptor_and_slogan(self):
        page = HomePage()
        try:
            self.assertEqual(page.slogan.text(), "让相册壁纸活跃起来")
            self.assertEqual(page.brand_en.text(), "pic-motion")
            self.assertFalse(hasattr(page, "home_version_badge"))
            labels = [label.text() for label in page.findChildren(QLabel)]
            self.assertTrue(any("图片动效" == text for text in labels))
            self.assertTrue(any("图片动效化与视频壁纸生成工具" in text for text in labels))
        finally:
            page.deleteLater()
            app.processEvents()


if __name__ == "__main__":
    unittest.main(verbosity=2)
