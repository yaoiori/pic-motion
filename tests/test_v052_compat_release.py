# -*- coding: utf-8 -*-
"""v0.52 打包布局与媒体工具兼容回归。"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from wallpaper_studio import media_tools


class MediaToolsCompatibilityTests(unittest.TestCase):
    def test_frozen_internal_bin_layout_is_supported(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            app_dir = root / "app"
            bin_dir = app_dir / "_internal" / "bin"
            bin_dir.mkdir(parents=True)
            ffmpeg_exe = bin_dir / "ffmpeg.exe"
            ffprobe_exe = bin_dir / "ffprobe.exe"
            ffmpeg_exe.write_bytes(b"fake-ffmpeg")
            ffprobe_exe.write_bytes(b"fake-ffprobe")

            with (
                mock.patch.object(media_tools, "app_root", return_value=root / "missing-meipass"),
                mock.patch.object(sys, "executable", str(app_dir / "WallpaperMotionStudio.exe")),
                mock.patch.object(media_tools.shutil, "which", return_value=None),
            ):
                self.assertEqual(Path(media_tools.ffmpeg_path()), ffmpeg_exe)
                self.assertEqual(Path(media_tools.ffprobe_path()), ffprobe_exe)

    def test_missing_binary_message_uses_platform_executable_name(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            with (
                mock.patch.object(media_tools, "app_root", return_value=root / "empty"),
                mock.patch.object(sys, "executable", str(root / "python.exe")),
                mock.patch.object(media_tools.shutil, "which", return_value=None),
            ):
                with self.assertRaisesRegex(RuntimeError, r"ffmpeg\.exe"):
                    media_tools.ffmpeg_path()
                with self.assertRaisesRegex(RuntimeError, r"ffprobe\.exe"):
                    media_tools.ffprobe_path()

    def test_posix_executable_name_does_not_append_exe(self):
        with mock.patch.object(media_tools.os, "name", "posix"):
            self.assertEqual(media_tools._executable_name("ffmpeg"), "ffmpeg")


class PackageCompatibilityTests(unittest.TestCase):
    def test_pyinstaller_spec_collects_slideshow_scripts(self):
        project_root = Path(__file__).resolve().parents[1]
        spec_text = (project_root / "WallpaperMotionStudio.spec").read_text(encoding="utf-8")
        script_path = project_root / "scripts" / "apply_windows_slideshow.ps1"

        self.assertTrue(script_path.is_file())
        self.assertIn('collect_tree(ROOT / "scripts", "scripts")', spec_text)


if __name__ == "__main__":
    unittest.main()
