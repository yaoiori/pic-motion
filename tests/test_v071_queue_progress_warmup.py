# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import sys
import threading
import time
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

from PySide6.QtWidgets import QApplication

from wallpaper_studio import i18n
from wallpaper_studio.app import MainWindow
from wallpaper_studio.catalog import EFFECTS
from wallpaper_studio import legacy_worker
from wallpaper_studio.media_tools import binary_signature, ffmpeg_path, ffprobe_path
from wallpaper_studio.tasks import TaskQueue

app = QApplication.instance() or QApplication([])


class V071QueueProgressWarmupTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.window = MainWindow()
        self.window._migration_timer.stop()
        self.window.queue._start_next = lambda: None
        self.window.queue._heartbeat_timer.stop()
        self.window.queue.warmup.start = lambda: None
        app.processEvents()

    def tearDown(self):
        self.window.queue.items.clear()
        self.window.close()
        app.processEvents()
        i18n.set_language("zh")

    def test_summary_card_is_compact_single_line_stats_and_progress_row(self):
        self.window.show()
        page = self.window._show_queue_page() or self.window._queue_page
        page.refresh()
        app.processEvents()

        margins = page.summary_card.layout().contentsMargins()
        self.assertLessEqual(margins.top(), 6)
        self.assertLessEqual(margins.bottom(), 6)
        self.assertLessEqual(page.stats_row.spacing(), 16)
        self.assertEqual(page.stat_values["total"].text(), "0")
        self.assertEqual(page.overall_bar.objectName(), "OverallBar")
        self.assertLessEqual(page.overall_bar.height(), 14)
        self.assertLessEqual(page.summary_card.height(), 68)

    def test_prepare_phase_uses_busy_bar_and_does_not_fake_overall_percent(self):
        queue = self.window.queue
        queue.enqueue(["C:/tmp/fake.png"], EFFECTS[0], "1080p", "C:/tmp/output")
        job_id = queue.items[0]["job_id"]
        queue.items[0].update({
            "status": "制作中",
            "busy": True,
            "started_at": time.monotonic(),
            "last_progress_at": time.monotonic(),
        })
        self.window.show()
        page = self.window._show_queue_page() or self.window._queue_page
        page.refresh()
        app.processEvents()

        self.assertTrue(queue.items[0]["busy"])
        row_bar = page._progress_bars[job_id]
        self.assertEqual((row_bar.minimum(), row_bar.maximum()), (0, 0))
        self.assertFalse(row_bar.isTextVisible())
        self.assertEqual((page.overall_bar.minimum(), page.overall_bar.maximum()), (0, 0))
        self.assertEqual(page.overall_percent.text(), "—")

        queue._on_progress(job_id, 5, "正在准备图片")
        page.refresh()
        self.assertTrue(queue.items[0]["busy"])
        self.assertEqual((row_bar.minimum(), row_bar.maximum()), (0, 0))

        queue._on_progress(job_id, 8, "正在制作动画（1/240）")
        page.refresh()
        self.assertFalse(queue.items[0]["busy"])
        self.assertEqual((row_bar.minimum(), row_bar.maximum()), (0, 100))
        self.assertEqual(row_bar.value(), 8)
        self.assertTrue(row_bar.isTextVisible())
        self.assertEqual(page.overall_bar.maximum(), 100)
        self.assertEqual(page.overall_percent.text(), "8%")

    def test_heartbeat_keeps_real_percent_but_updates_elapsed(self):
        queue = self.window.queue
        queue.enqueue(["C:/tmp/fake.png"], EFFECTS[0], "1080p", "C:/tmp/output")
        item = queue.items[0]
        job_id = item["job_id"]
        item.update({
            "status": "制作中",
            "busy": False,
            "started_at": time.monotonic() - 40.0,
            "last_progress_at": time.monotonic(),
        })
        queue._on_progress(job_id, 34, "正在制作动画（82/240）")
        item["started_at"] = time.monotonic() - 40.0
        item["last_progress_at"] = time.monotonic()
        queue._heartbeat()
        self.assertEqual(item["percent"], 34)
        self.assertGreaterEqual(item["elapsed_seconds"], 40.0)
        self.assertIsNotNone(item["eta_seconds"])

    def test_category_and_queue_pages_start_background_warmup(self):
        with patch.object(self.window.queue.warmup, "start") as start:
            self.window.open_category("推荐特效")
            self.assertEqual(start.call_count, 1)
            self.window._show_queue_page()
            self.assertEqual(start.call_count, 2)

    def test_enqueue_passes_completed_warmup_hint_to_render_task(self):
        queue = TaskQueue()
        queue._heartbeat_timer.stop()
        queue.warmup._result = {
            "available": True,
            "nvenc": True,
            "libx265": True,
            "ffmpeg_path": ffmpeg_path(),
            "ffprobe_path": ffprobe_path(),
            "ffmpeg_signature": binary_signature(ffmpeg_path()),
            "ffprobe_signature": binary_signature(ffprobe_path()),
            "created_at_epoch": time.time(),
        }

        with patch("wallpaper_studio.tasks.RenderTask") as task_cls:
            task_cls.return_value.progress.connect = lambda *_args: None
            task_cls.return_value.succeeded.connect = lambda *_args: None
            task_cls.return_value.failed.connect = lambda *_args: None
            task_cls.return_value.canceled.connect = lambda *_args: None
            task_cls.return_value.finished.connect = lambda *_args: None
            queue.enqueue(["C:/tmp/fake.png"], EFFECTS[0], "1080p", "C:/tmp/output")

        hint = task_cls.call_args.kwargs["encoder_hint"]
        self.assertTrue(hint["nvenc"])
        self.assertEqual(hint["ffmpeg_path"], ffmpeg_path())

    def test_worker_reuses_valid_warmup_hint_without_reprobing(self):
        hint = {
            "nvenc": True,
            "libx265": True,
            "ffmpeg_path": ffmpeg_path(),
            "ffprobe_path": ffprobe_path(),
            "ffmpeg_signature": binary_signature(ffmpeg_path()),
            "ffprobe_signature": binary_signature(ffprobe_path()),
            "created_at_epoch": time.time(),
        }
        with (
            patch.object(legacy_worker, "probe_nvenc", side_effect=AssertionError("should not reprobe nvenc")),
            patch.object(legacy_worker, "probe_libx265", side_effect=AssertionError("should not reprobe x265")),
        ):
            self.assertEqual(legacy_worker.resolve_encoder_availability({"encoder_hint": hint}), (True, True))

    def test_worker_reprobes_when_warmup_hint_is_stale(self):
        hint = {
            "nvenc": True,
            "libx265": True,
            "ffmpeg_path": ffmpeg_path(),
            "ffprobe_path": ffprobe_path(),
            "ffmpeg_signature": binary_signature(ffmpeg_path()),
            "ffprobe_signature": binary_signature(ffprobe_path()),
            "created_at_epoch": time.time() - 10000,
        }
        # 前面的 UI 测试可能留下守护型编码预热线程；它们会调用同一组 probe 函数。
        # 本用例断言的是当前 worker 调用次数，因此先等这些只读预热线程结束，避免全局 mock 计数串扰。
        for thread in threading.enumerate():
            if thread.name == "pic-motion-render-warmup" and thread.is_alive():
                thread.join(timeout=10)
        remaining_warmup_threads = [
            thread for thread in threading.enumerate()
            if thread.name == "pic-motion-render-warmup" and thread.is_alive()
        ]
        self.assertFalse(remaining_warmup_threads, "encoder warmup threads did not finish before mock-count assertion")

        with (
            patch.object(legacy_worker, "probe_nvenc", return_value=False) as nvenc,
            patch.object(legacy_worker, "probe_libx265", return_value=True) as x265,
        ):
            self.assertEqual(legacy_worker.resolve_encoder_availability({"encoder_hint": hint}), (False, True))
        nvenc.assert_called_once()
        x265.assert_called_once()


if __name__ == "__main__":
    unittest.main(verbosity=2)
