# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import subprocess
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

from PySide6.QtCore import QTimer
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QHBoxLayout, QMessageBox, QPushButton

from wallpaper_studio import i18n, windowless
from wallpaper_studio.app import MainWindow, QueuePage
from wallpaper_studio.catalog import EFFECTS
from wallpaper_studio.tasks import TaskQueue

app = QApplication.instance() or QApplication([])


class V072QueueInlineWindowlessTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp.name)
        self.queue = TaskQueue()
        self.queue._start_next = lambda: None
        self.queue._heartbeat_timer.stop()
        self.queue.enqueue(
            [str(self.tmp_path / "photo.png")],
            {"id": "test-effect", "name": "测试效果", "category": "推荐特效"},
            "1080p",
            str(self.tmp_path),
        )
        self.page = QueuePage(self.queue)
        app.processEvents()

    def tearDown(self):
        self.page.close()
        self.queue.items.clear()
        self.tmp.cleanup()
        i18n.set_language("zh")
        app.processEvents()

    def test_seven_queue_actions_share_one_compact_row(self):
        self.assertIsInstance(self.page.controls_layout, QHBoxLayout)
        buttons = [
            self.page.controls_layout.itemAt(i).widget()
            for i in range(self.page.controls_layout.count())
        ]
        self.assertEqual(len(buttons), 7)
        self.assertTrue(all(isinstance(button, QPushButton) for button in buttons))
        self.assertTrue(all(button.objectName() == "QueueToolButton" for button in buttons))
        heights = [(button.text(), button.minimumHeight(), button.maximumHeight()) for button in buttons]
        self.assertTrue(all(max_height <= 30 for _, _, max_height in heights), heights)
        self.assertEqual(
            [button.text() for button in buttons],
            ["暂停队列", "取消当前", "重试所选", "重试失败", "移除所选", "清除结束", "刷新"],
        )

    def test_promo_strip_is_at_top_and_old_bottom_cards_are_removed(self):
        self.assertFalse(hasattr(self.page, "promo_row"))
        self.assertFalse(hasattr(self.page, "promo_tools_card"))
        self.assertFalse(hasattr(self.page, "promo_home_card"))
        root = self.page.layout()
        self.assertLess(root.indexOf(self.page.promo_strip), root.indexOf(self.page.table))
        self.assertEqual(self.page.promo_tools_btn.text(), "更多工具")
        self.assertEqual(self.page.promo_home_btn.text(), "个人主页")

        self.queue.items[0]["status"] = "制作中"
        self.queue.queue_changed.emit()
        app.processEvents()
        self.assertFalse(self.page.promo_strip.isHidden())

    def test_failed_error_uses_inline_panel_without_message_box(self):
        item = self.queue.items[0]
        item.update(status="失败", error="simulated render failure")
        self.queue.queue_changed.emit()
        app.processEvents()
        self.page.table.selectRow(0)

        with patch("wallpaper_studio.app.QMessageBox", create=True) as message_box:
            self.page._show_error()

        message_box.assert_not_called()
        self.assertFalse(self.page.error_panel.isHidden())
        self.assertIn("simulated render failure", self.page.error_panel.toPlainText())
        self.assertFalse(self.page.notice_label.isHidden())
        job_id = item["job_id"]
        self.assertEqual(self.page._progress_bars[job_id].value(), 0)
        self.assertEqual(self.page.overall_percent.text(), "0%")
        stage_label = self.page._stage_labels[job_id]
        self.assertEqual(stage_label.text(), "失败，可查看原因")
        self.assertNotIn("正在制作动画", stage_label.text())

    def test_canceled_row_does_not_keep_render_stage(self):
        item = self.queue.items[0]
        item.update(status="已取消", stage="正在制作动画（51/150）")
        self.queue.queue_changed.emit()
        app.processEvents()

        stage_label = self.page._stage_labels[item["job_id"]]
        self.assertEqual(stage_label.text(), "已取消")
        self.assertNotIn("正在制作动画", stage_label.text())

    def test_remove_running_item_uses_inline_notice(self):
        self.queue.items[0]["status"] = "制作中"
        self.queue.queue_changed.emit()
        app.processEvents()
        self.page.table.selectRow(0)

        with patch("wallpaper_studio.app.QMessageBox", create=True) as message_box:
            self.page._remove_selected()

        message_box.assert_not_called()
        self.assertFalse(self.page.notice_label.isHidden())
        self.assertIn("先取消", self.page.notice_label.text())


class V072InlineDecisionTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.window = MainWindow()
        self.window._migration_timer.stop()
        self.window.queue._start_next = lambda: None
        self.window.show()
        app.processEvents()

    def tearDown(self):
        self.window.queue.items.clear()
        self.window.close()
        app.processEvents()
        i18n.set_language("zh")

    def test_inline_ask_returns_clicked_value_and_hides_bar(self):
        def click_primary():
            button = self.window.decision_buttons.itemAt(0).widget()
            button.click()

        QTimer.singleShot(100, click_primary)
        result = self.window._inline_ask(
            "测试内联提示",
            [("继续", True, "InlineDecisionPrimary"), ("取消", False, "InlineDecisionButton")],
            default=True,
            title="测试标题",
        )

        self.assertIs(result, True)
        self.assertFalse(self.window.decision_bar.isVisible())

    def test_low_resolution_confirmation_does_not_create_message_box(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            image = QImage(320, 240, QImage.Format_RGB32)
            image.fill(0xFF38BDF8)
            image_path = Path(temp_dir) / "low.png"
            self.assertTrue(image.save(str(image_path)))

            with (
                patch.object(self.window, "_inline_ask", return_value=False) as ask,
                patch("wallpaper_studio.app.QMessageBox", create=True) as message_box,
            ):
                accepted = self.window._confirm_low_resolution_images([str(image_path)])

            self.assertFalse(accepted)
            ask.assert_called_once()
            message_box.warning.assert_not_called()
            message_box.information.assert_not_called()


class V072LegacyRenderServiceConsistencyTests(unittest.TestCase):
    def test_debug_render_service_uses_silent_hevc_and_cpu_fallback(self):
        from wallpaper_studio import render_service

        with tempfile.TemporaryDirectory() as temp_dir:
            frame_dir = Path(temp_dir)
            output = frame_dir / "preview.mp4"
            log_file = frame_dir / "ffmpeg.log"

            nvenc_command = render_service._hevc_encode_command(
                frame_dir, 30, output, log_file, nvenc=True
            )
            cpu_command = render_service._hevc_encode_command(
                frame_dir, 30, output, log_file, nvenc=False
            )

        self.assertIn("-an", nvenc_command)
        self.assertIn("hevc_nvenc", nvenc_command)
        self.assertIn("hvc1", nvenc_command)
        self.assertNotIn("anullsrc", nvenc_command)
        self.assertNotIn("aac", nvenc_command)
        self.assertIn("-an", cpu_command)
        self.assertIn("libx265", cpu_command)
        self.assertIn("hvc1", cpu_command)
        self.assertNotIn("hevc_nvenc", cpu_command)
        self.assertNotIn("anullsrc", cpu_command)
        self.assertNotIn("aac", cpu_command)

    def test_no_actual_message_box_calls_remain_in_package(self):
        package_dir = ROOT / "wallpaper_studio"
        offenders = []
        for path in package_dir.glob("*.py"):
            text = path.read_text(encoding="utf-8")
            if "QMessageBox.information(" in text or "QMessageBox.warning(" in text:
                offenders.append(path.name)
            if "QMessageBox.critical(" in text or "QMessageBox.question(" in text:
                offenders.append(path.name)
            if "QMessageBox.about(" in text:
                offenders.append(path.name)
        self.assertEqual(offenders, [])


class V072WindowlessSubprocessTests(unittest.TestCase):
    def test_installed_wrapper_runs_normal_process(self):
        self.assertTrue(windowless._INSTALLED)
        self.assertEqual(subprocess.Popen.__name__, "WindowlessPopen")
        result = subprocess.run(
            [sys.executable, "-c", "print('ok')"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "ok")

    def test_popen_wrapper_injects_no_window_flags(self):
        original_popen = subprocess.Popen.__mro__[1]
        old_popen = subprocess.Popen
        old_installed = windowless._INSTALLED
        try:
            subprocess.Popen = original_popen
            windowless._INSTALLED = False
            with patch.object(original_popen, "__init__", return_value=None) as init:
                self.assertTrue(windowless.install_windowless_subprocess())
                subprocess.Popen(["ffmpeg.exe", "-version"])

            kwargs = init.call_args.kwargs
            self.assertTrue(kwargs["creationflags"] & 0x08000000)
            self.assertTrue(kwargs["startupinfo"].dwFlags & 0x00000001)
            self.assertEqual(kwargs["startupinfo"].wShowWindow, 0)
        finally:
            subprocess.Popen = old_popen
            windowless._INSTALLED = old_installed


if __name__ == "__main__":
    unittest.main(verbosity=2)
