# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from tests import _test_env  # noqa: F401
except ImportError:
    import _test_env  # noqa: F401

from PySide6.QtWidgets import QApplication

from wallpaper_studio import diagnostics, i18n, legacy_worker
from wallpaper_studio.app import QueuePage
from wallpaper_studio.catalog import AUTHOR, AUTHOR_HOME_URL, AUTHOR_TOOLS_URL
from wallpaper_studio.tasks import TaskQueue

app = QApplication.instance() or QApplication([])


class V069QueuePromoCompatibilityTests(unittest.TestCase):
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

    def test_promo_strip_hidden_when_queue_is_idle(self):
        self.queue.items[0]["status"] = "完成"
        self.queue.queue_changed.emit()
        app.processEvents()
        self.assertTrue(self.page.promo_strip.isHidden())

    def test_promo_strip_shows_while_waiting_or_running_and_hides_after_finish(self):
        item = self.queue.items[0]
        item.update(status="等待中")
        self.queue.queue_changed.emit()
        app.processEvents()
        self.assertFalse(self.page.promo_strip.isHidden())
        self.assertEqual(self.page.promo_tools_btn.text(), "更多工具")
        self.assertEqual(self.page.promo_home_btn.text(), "个人主页")

        item.update(status="制作中", percent=12, stage="正在制作动画")
        self.queue.queue_changed.emit()
        app.processEvents()
        self.assertFalse(self.page.promo_strip.isHidden())

        item.update(status="完成", percent=100, stage="已完成", result={"output": "C:/tmp/out.mp4"})
        self.queue.queue_changed.emit()
        app.processEvents()
        self.assertTrue(self.page.promo_strip.isHidden())

    def test_status_change_reuses_progress_cell_and_updates_completed_state(self):
        item = self.queue.items[0]
        progress_cell = self.page.table.cellWidget(0, 4)
        stage_label = self.page._stage_labels[item["job_id"]]

        item.update(status="制作中", percent=34, stage="正在制作动画", eta_seconds=125)
        self.queue.queue_changed.emit()
        app.processEvents()
        self.assertIs(self.page.table.cellWidget(0, 4), progress_cell)
        self.assertIs(self.page._stage_labels[item["job_id"]], stage_label)
        self.assertIn("正在制作动画", stage_label.text())

        item.update(
            status="完成", percent=100, stage="已完成", eta_seconds=0,
            result={"output": "C:/tmp/out.mp4"},
        )
        self.queue.queue_changed.emit()
        app.processEvents()
        self.assertIs(self.page.table.cellWidget(0, 4), progress_cell)
        self.assertIs(self.page._stage_labels[item["job_id"]], stage_label)
        self.assertEqual(stage_label.text(), "已完成")
        self.assertEqual(self.page._action_buttons[item["job_id"]].text(), "打开")
        self.assertEqual(self.page.stat_values["done"].text(), "1")

    def test_promo_buttons_open_verified_author_urls(self):
        self.queue.items[0]["status"] = "制作中"
        self.queue.queue_changed.emit()
        app.processEvents()

        with patch("wallpaper_studio.app.open_url") as open_url_mock:
            self.page.promo_tools_btn.click()
            self.page.promo_home_btn.click()

        self.assertEqual(open_url_mock.call_count, 2)
        self.assertEqual(open_url_mock.call_args_list[0].args[0], AUTHOR_TOOLS_URL)
        self.assertEqual(open_url_mock.call_args_list[1].args[0], AUTHOR_HOME_URL)
        self.assertEqual(AUTHOR_HOME_URL, AUTHOR)

    def test_promo_strip_translates_to_english(self):
        i18n.set_language("en")
        try:
            i18n.retranslate_tree(self.page)
            app.processEvents()
            self.assertEqual(self.page.promo_tools_btn.text(), "More tools")
            self.assertEqual(self.page.promo_home_btn.text(), "Profile")
        finally:
            i18n.set_language("zh")

    def test_nvenc_probe_checks_production_encoder_options(self):
        completed = MagicMock(returncode=0)
        with patch.object(legacy_worker, "ffmpeg_path", return_value="ffmpeg.exe"), \
                patch.object(legacy_worker.subprocess, "run", return_value=completed) as run_mock:
            self.assertTrue(legacy_worker.probe_nvenc())

        command = run_mock.call_args.args[0]
        self.assertIn("hevc_nvenc", command)
        self.assertIn("p7", command)
        self.assertIn("hvc1", command)
        self.assertIn("-rc-lookahead", command)

    def test_libx265_probe_uses_software_encoder(self):
        completed = MagicMock(returncode=0)
        with patch.object(legacy_worker, "ffmpeg_path", return_value="ffmpeg.exe"), \
                patch.object(legacy_worker.subprocess, "run", return_value=completed) as run_mock:
            self.assertTrue(legacy_worker.probe_libx265())

        command = run_mock.call_args.args[0]
        self.assertIn("libx265", command)
        self.assertIn("yuv420p", command)

    def test_diagnostics_bundle_contains_compatibility_report(self):
        compatibility = {
            "qt_version": "6.8.3",
            "ffmpeg_version": "ffmpeg test",
            "ffmpeg_path": "C:/tools/ffmpeg.exe",
            "ffprobe_path": "C:/tools/ffprobe.exe",
            "ffmpeg_encoders": ["V....D hevc_nvenc", "V....D libx265"],
            "gpu_windows": "Test GPU",
            "gpu_nvidia": "Test NVIDIA",
            "windows_support_note": "test note",
        }
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp) / "diagnostics.zip"
            with patch.object(diagnostics, "collect_compatibility_info", return_value=compatibility):
                diagnostics.export_diagnostic_bundle(bundle)

            with zipfile.ZipFile(bundle) as archive:
                names = set(archive.namelist())
                self.assertIn("compatibility-report.txt", names)
                app_info = json.loads(archive.read("app_info.json").decode("utf-8"))
                report = archive.read("compatibility-report.txt").decode("utf-8")

        self.assertEqual(app_info["qt_version"], "6.8.3")
        self.assertIn("hevc_nvenc", report)
        self.assertIn("Test GPU", report)


if __name__ == "__main__":
    unittest.main(verbosity=2)
