# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import sys
import tempfile
import time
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
from wallpaper_studio.app import MainWindow
from wallpaper_studio.catalog import EFFECTS
from wallpaper_studio.store import default_output_dir

app = QApplication.instance() or QApplication([])


class V036UXRefinementTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.window = MainWindow()
        self.window._migration_timer.stop()

    def tearDown(self):
        self.window.queue.items.clear()
        self.window.close()
        i18n.set_language("zh")

    def _make_images(self, directory: Path, count: int) -> list[str]:
        paths = []
        for index in range(count):
            image = QImage(24, 24, QImage.Format_RGB32)
            image.fill(0xFF38BDF8)
            path = directory / f"image-{index}.png"
            self.assertTrue(image.save(str(path)))
            paths.append(str(path))
        return paths

    def test_batch_entry_opens_separate_batch_page_and_keeps_list_state(self):
        home = self.window.home
        self.assertEqual(home.batch_entry_btn.text(), "批量队列\n多图逐张制作")
        self.assertEqual(home.batch_entry_btn.objectName(), "BatchIconButton")

        home.batch_entry_btn.click()
        self.assertIs(self.window.stack.currentWidget(), self.window.batch_page)
        self.assertIs(self.window.batch_page.batch_card, home.batch_card)

        with tempfile.TemporaryDirectory() as temp_dir:
            paths = self._make_images(Path(temp_dir), 2)
            self.assertEqual(home.add_images(paths, "batch"), 2)

        self.assertEqual(home.batch_list.count(), 2)
        self.assertEqual(home.active_mode(), "batch")
        self.assertEqual(self.window.current_mode, "batch")

    def test_category_buttons_are_compact_five_columns_without_counts(self):
        home = self.window.home
        self.assertEqual(len(home.category_buttons), 7)
        self.assertEqual(home.category_grid.columnCount(), 5)
        for button, category in home.category_buttons:
            self.assertEqual(button.text(), i18n.tr_category_short(category))
            self.assertEqual(button.toolTip(), category)
            self.assertNotIn("款", button.text())
            self.assertLessEqual(button.maximumHeight(), 54)

    def test_default_output_folder_is_desktop(self):
        self.assertEqual(
            self.window.home.output_edit.text(),
            str(default_output_dir()),
        )
        self.assertTrue(self.window.home.output_edit.text().replace("/", "\\").endswith("Desktop"))

    def test_enqueue_derives_batch_mode_from_actual_images(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            image_paths = self._make_images(temp_path, 2)
            self.window.home.output_edit.setText(str(temp_path / "output"))
            self.window.home.add_images(image_paths, "batch")

            # 模拟用户先停留在单文件页，再通过批量列表添加图片后的旧状态。
            self.window.current_mode = "single"
            self.window.queue._start_next = lambda: None

            with (
                patch.object(self.window, "_confirm_low_resolution_images", return_value=True),
                patch.object(self.window, "_confirm_aspect_ratio_images", return_value="cover"),
                patch("wallpaper_studio.app.save_settings"),
            ):
                self.window.enqueue_effect(EFFECTS[0])

            self.assertEqual(len(self.window.queue.items), 2)
            self.assertTrue(all(item["mode"] == "batch" for item in self.window.queue.items))
            self.assertEqual(self.window.current_mode, "batch")
            self.assertEqual(self.window.category_page.enqueue_btn.text(), "加入批量制作队列")

    def test_task_failure_does_not_show_modal_dialog(self):
        with patch("PySide6.QtWidgets.QMessageBox.warning") as warning:
            self.window._task_failed("job-1", "simulated failure")
        warning.assert_not_called()
        self.assertIn("队列", self.window.statusBar().currentMessage())

    def test_legacy_migration_runs_in_background(self):
        with patch(
            "wallpaper_studio.app.migrate_legacy_output_folder",
            return_value={"moved": ["old-folder"]},
        ):
            self.window._start_migration_worker()
            self.assertIsNotNone(self.window._migration_thread)
            self.window._migration_thread.join(2)
            self.assertFalse(self.window._migration_thread.is_alive())

            deadline = time.time() + 2
            while time.time() < deadline and "已整理" not in self.window.statusBar().currentMessage():
                app.processEvents()
                time.sleep(0.02)

        self.assertIn("已整理", self.window.statusBar().currentMessage())

    def test_batch_entry_and_page_translate_with_language(self):
        with patch("wallpaper_studio.app.save_settings"):
            self.window._toggle_language()
        self.assertEqual(i18n.language(), "en")
        self.assertEqual(self.window.home.batch_entry_btn.text(), "Batch queue\nRender multiple images")
        self.assertEqual(self.window.batch_page.continue_btn.text(), "Next: choose an effect category")
        self.assertEqual(self.window.batch_page.back_btn.text(), "← Back to home")

        with patch("wallpaper_studio.app.save_settings"):
            self.window._toggle_language()
        self.assertEqual(i18n.language(), "zh")
        self.assertEqual(self.window.home.batch_entry_btn.text(), "批量队列\n多图逐张制作")
        self.assertEqual(self.window.batch_page.continue_btn.text(), "下一步：选择效果分类")


if __name__ == "__main__":
    unittest.main(verbosity=2)
