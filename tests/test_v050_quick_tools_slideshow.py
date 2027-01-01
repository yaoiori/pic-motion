# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from tests import _test_env  # noqa: F401
except ImportError:
    import _test_env  # noqa: F401

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog

from wallpaper_studio import i18n, slideshow
import wallpaper_studio.app as app_module
from wallpaper_studio.app import MainWindow
from wallpaper_studio.catalog import EFFECTS, VERSION
from wallpaper_studio.runtime_contract import (
    OUTPUT_ROUTES, RUNTIME_KINDS, SUPPORTED_EFFECT_RUNTIMES,
)
from wallpaper_studio.slideshow_ui import SlideshowDialog

app = QApplication.instance() or QApplication([])


class V050SlideshowBackendTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def _image(self, name: str) -> Path:
        path = self.root / name
        path.write_bytes(b"fake-image")
        return path

    def test_stage_deduplicates_filters_and_prefixes_names(self):
        a = self._image("a.jpg")
        b = self._image("b.PNG")
        duplicate = self.root / "a-copy.jpg"
        duplicate.write_bytes(a.read_bytes())
        txt = self.root / "note.txt"
        txt.write_text("not image", encoding="utf-8")
        target = self.root / "staged"

        folder, copied = slideshow.stage_images([a, b, a, duplicate, txt], target)

        self.assertEqual(folder, target)
        self.assertEqual(len(copied), 3)  # a、b、重复路径；不同文件内容的 a-copy 仍保留
        names = [p.name for p in copied]
        self.assertTrue(names[0].startswith("0001_"))
        self.assertTrue(names[1].startswith("0002_"))
        self.assertTrue(all(p.is_file() for p in copied))

    def test_powershell_script_is_packaged_in_project(self):
        self.assertTrue(slideshow.powershell_script_path().is_file())

    def test_build_command_uses_hidden_powershell_and_fill_position(self):
        command = slideshow.build_apply_command(self.root, 30_000, False)
        self.assertEqual(command[0], "powershell.exe")
        self.assertIn("-ExecutionPolicy", command)
        self.assertIn("Bypass", command)
        self.assertIn("-TickMs", command)
        self.assertEqual(command[command.index("-TickMs") + 1], "30000")
        self.assertEqual(command[command.index("-Shuffle") + 1], "0")
        self.assertEqual(command[command.index("-Position") + 1], "4")

    @unittest.skipUnless(sys.platform == "win32", "Windows COM slideshow is Windows-only")
    def test_apply_uses_no_window_runner_and_returns_count(self):
        self._image("one.jpg")
        self._image("two.png")
        captured = {}

        def fake_runner(command, **kwargs):
            captured["command"] = command
            captured["kwargs"] = kwargs
            return SimpleNamespace(returncode=0, stdout="OK", stderr="")

        result = slideshow.apply_windows_slideshow(
            self.root, interval_ms=10_000, shuffle=True, runner=fake_runner
        )

        self.assertEqual(result.image_count, 2)
        self.assertEqual(result.interval_ms, 10_000)
        self.assertTrue(result.shuffle)
        self.assertEqual(captured["command"][-1], "4")
        self.assertEqual(captured["kwargs"]["creationflags"] & slideshow.CREATE_NO_WINDOW,
                         slideshow.CREATE_NO_WINDOW)
        self.assertIn("startupinfo", captured["kwargs"])

    def test_apply_reports_powershell_failure(self):
        self._image("one.jpg")

        def failed_runner(command, **kwargs):
            return SimpleNamespace(returncode=1, stdout="", stderr="COM failed")

        with self.assertRaisesRegex(RuntimeError, "COM failed"):
            slideshow.apply_windows_slideshow(self.root, runner=failed_runner)

    def test_empty_folder_rejected_before_com_call(self):
        empty = self.root / "empty"
        empty.mkdir()
        with self.assertRaises(ValueError):
            slideshow.apply_windows_slideshow(empty, runner=lambda *a, **k: None)


class V050RuntimeContractTests(unittest.TestCase):
    def test_current_catalog_is_prerendered_video_only(self):
        self.assertTrue(EFFECTS)
        for effect in EFFECTS:
            self.assertIn(effect["runtime"], RUNTIME_KINDS)
            self.assertIn(effect["output_route"], OUTPUT_ROUTES)
            self.assertEqual(effect["runtime"], "video")
            self.assertEqual(effect["output_route"], "prerendered-video-file")
        self.assertEqual(SUPPORTED_EFFECT_RUNTIMES, {"video"})


class V050MenuEntryUiTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.window = MainWindow()
        self.window._migration_timer.stop()

    def tearDown(self):
        self.window.queue.items.clear()
        self.window.close()
        i18n.set_language("zh")

    def test_version_and_entries_live_in_tools_menu(self):
        self.assertEqual(VERSION, "0.53")
        self.assertEqual(self.window.tools_menu.title(), "工具")
        self.assertEqual(self.window.preset_share_action.text(), "预设分享")
        self.assertEqual(self.window.slideshow_action.text(), "背景幻灯片一键制作")

        home = self.window.home
        self.assertFalse(hasattr(home, "preset_share_btn"))
        self.assertFalse(hasattr(home, "slideshow_btn"))
        self.assertFalse(hasattr(home, "quick_bar"))

    def test_preset_menu_action_shows_inline_placeholder(self):
        with patch.object(self.window, "_inline_ask", return_value=True) as ask:
            self.window.preset_share_action.trigger()
        ask.assert_called_once()
        self.assertEqual(ask.call_args.kwargs["title"], "预设分享")

    def test_slideshow_menu_action_lazily_opens_dialog(self):
        self.assertFalse(hasattr(app_module, "SlideshowDialog"))
        created = []
        exec_calls = []

        class FakeDialog(QDialog):
            def __init__(self, paths, parent=None):
                super().__init__(parent)
                created.append((paths, parent))

            def exec(self):
                exec_calls.append(1)
                return 0

        with patch("wallpaper_studio.slideshow_ui.SlideshowDialog", FakeDialog):
            self.window.slideshow_action.trigger()

        self.assertEqual(len(created), 1)
        self.assertEqual(len(exec_calls), 1)
        self.assertIs(created[0][1], self.window)

    def test_english_retranslation_covers_tools_menu(self):
        i18n.set_language("en")
        i18n.retranslate_tree(self.window)
        self.assertEqual(self.window.tools_menu.title(), "Tools")
        self.assertEqual(self.window.preset_share_action.text(), "Preset sharing")
        self.assertEqual(self.window.slideshow_action.text(), "Image slideshow setup")


class V050SlideshowDialogTests(unittest.TestCase):
    def tearDown(self):
        i18n.set_language("zh")

    def test_dialog_applies_with_selected_interval_and_shuffle(self):
        i18n.set_language("en")
        with tempfile.TemporaryDirectory() as tmp:
            image = Path(tmp) / "a.jpg"
            image.write_bytes(b"fake")
            dialog = SlideshowDialog([image])
            applied = {}

            def fake_create(paths, interval_ms, shuffle, runner=None):
                applied.update(paths=paths, interval_ms=interval_ms, shuffle=shuffle)
                return slideshow.SlideshowResult(Path(tmp), 1, interval_ms, shuffle)

            with patch("wallpaper_studio.slideshow_ui.create_and_apply_slideshow", fake_create):
                dialog.interval_combo.setCurrentIndex(1)
                dialog.shuffle_check.setChecked(False)
                dialog.apply_slideshow()

            self.assertEqual(applied["interval_ms"], 30_000)
            self.assertFalse(applied["shuffle"])
            self.assertIn("Applied 1 images", dialog.status_label.text())
            dialog.close()

    def test_dialog_requires_image(self):
        dialog = SlideshowDialog([])
        dialog.apply_slideshow()
        self.assertIn("请至少选择一张图片", dialog.status_label.text())
        dialog.close()

    def test_dialog_uses_section_title_and_elided_path_list(self):
        dialog = SlideshowDialog([])
        self.assertEqual(dialog.title_label.objectName(), "SectionTitle")
        self.assertEqual(
            dialog.image_list.horizontalScrollBarPolicy(),
            Qt.ScrollBarAlwaysOff,
        )
        dialog.close()


if __name__ == "__main__":
    unittest.main()
