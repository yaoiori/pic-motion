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

try:
    from tests import _test_env  # noqa: F401
except ImportError:
    import _test_env  # noqa: F401

from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from wallpaper_studio import i18n
from wallpaper_studio.app import MainWindow
from wallpaper_studio.catalog import EFFECTS, RESOLUTIONS
from wallpaper_studio.image_fit import (
    CANVAS_RATIO_4_3,
    CANVAS_RATIO_16_9,
    count_canvas_ratios,
)
from wallpaper_studio.tasks import TaskQueue, estimate_task_seconds

app = QApplication.instance() or QApplication([])


def make_image(path: Path, width: int, height: int) -> str:
    image = QImage(width, height, QImage.Format_RGB32)
    image.fill(0xFF38BDF8)
    assert image.save(str(path))
    return str(path)


class V068RatioFontProgressTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.window = MainWindow()
        self.window._migration_timer.stop()
        self.window.queue._start_next = lambda: None
        self.window.queue._heartbeat_timer.stop()
        app.processEvents()

    def tearDown(self):
        self.window.queue.items.clear()
        self.window.close()
        app.processEvents()
        i18n.set_language("zh")

    def test_ratio_counts_and_estimate_uses_native_engine_size(self):
        self.assertEqual(
            count_canvas_ratios([("a", 1280, 960), ("b", 1920, 1080), ("c", 1080, 1080)]),
            {CANVAS_RATIO_4_3: 1, CANVAS_RATIO_16_9: 1, "other": 1},
        )

        effect = next(item for item in EFFECTS if item["id"] == "wisp-arc-ribbon-60")
        total, render = estimate_task_seconds(effect, "1080p", RESOLUTIONS["1080p"])
        # 720p 原生引擎优化后，8 秒 60fps 不应再按 1080p 像素量估算成十分钟；
        # 估算需覆盖脚本内编码与质检，不能只按纯 draw 帧耗时压低。
        self.assertLess(total, 230.0)
        self.assertGreater(render, 150.0)
        self.assertLess(render, 180.0)

    def test_4x3_estimate_uses_forced_native_canvas_size(self):
        effect = next(item for item in EFFECTS if item["id"] == "wisp-arc-ribbon-60")
        _, render_720 = estimate_task_seconds(effect, "720p_4x3", RESOLUTIONS["720p_4x3"])
        _, render_1080 = estimate_task_seconds(effect, "1080p_4x3", RESOLUTIONS["1080p_4x3"])
        # 4:3 worker 会把引擎画布强制改写为成品尺寸；1080p_4x3 的像素量约为 720p_4x3 的 2.25 倍。
        self.assertGreater(render_1080, 250.0)
        self.assertGreater(render_1080 / render_720, 1.8)
        self.assertLess(render_1080 / render_720, 2.3)

    def test_single_4x3_image_shows_one_click_suggestion(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            image_path = make_image(Path(temp_dir) / "photo-4x3.png", 1280, 960)
            home = self.window.home
            home.set_resolution("1080p")
            home.add_images([image_path], "single")
            app.processEvents()

            self.assertTrue(home.aspect_suggest_btn.isVisibleTo(home))
            self.assertIn("4:3", home.aspect_suggest_btn.text())

            home.aspect_suggest_btn.click()
            app.processEvents()
            self.assertTrue(home.radio_4x3.isChecked())
            self.assertEqual(home.selected_resolution(), "1080p_4x3")
            self.assertFalse(home.aspect_suggest_btn.isVisibleTo(home))

    def test_batch_mixed_ratios_requires_one_unified_canvas(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            four_three = make_image(root / "a-4x3.png", 1280, 960)
            sixteen_nine = make_image(root / "b-16x9.png", 1920, 1080)
            home = self.window.home
            home.set_resolution("1080p")
            home.add_images([four_three, sixteen_nine], "batch")

            with patch.object(self.window, "_inline_ask", return_value="4:3") as ask:
                result = self.window._confirm_batch_canvas_ratio(
                    [four_three, sixteen_nine], "1080p"
                )

            self.assertEqual(result, "1080p_4x3")
            self.assertEqual(home.selected_resolution(), "1080p_4x3")
            message = ask.call_args.args[0]
            self.assertIn("4:3 图片：1 张", message)
            self.assertIn("16:9 或其他横图：1 张", message)

    def test_batch_cancel_keeps_current_ratio(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            four_three = make_image(root / "a-4x3.png", 1280, 960)
            sixteen_nine = make_image(root / "b-16x9.png", 1920, 1080)
            home = self.window.home
            home.set_resolution("1080p")
            home.add_images([four_three, sixteen_nine], "batch")

            with patch.object(self.window, "_inline_ask", return_value=None):
                result = self.window._confirm_batch_canvas_ratio(
                    [four_three, sixteen_nine], "1080p"
                )

            self.assertIsNone(result)
            self.assertEqual(home.selected_resolution(), "1080p")

    def test_heartbeat_does_not_fake_percent_without_real_frame_events(self):
        queue = TaskQueue()
        queue._start_next = lambda: None
        queue._heartbeat_timer.stop()
        effect = EFFECTS[0]
        queue.enqueue(["C:/tmp/fake.png"], effect, "1080p", "C:/tmp/output")
        item = queue.items[0]
        item.update({
            "status": "制作中",
            "busy": True,
            "started_at": time.monotonic() - 20.0,
            "last_progress_at": None,
            "reported_percent": 10,
            "percent": 10,
            "estimated_seconds": 300.0,
            "estimated_render_seconds": 260.0,
        })

        queue._heartbeat()
        self.assertEqual(item["percent"], 10)
        self.assertTrue(item["busy"])
        self.assertGreater(item["eta_seconds"], 200.0)
        self.assertGreaterEqual(item["elapsed_seconds"], 20.0)

        queue._on_progress(item["job_id"], 50, "正在制作动画（120/240）")
        self.assertFalse(item["busy"])
        self.assertEqual(item["percent"], 50)
        queue._heartbeat()
        self.assertGreaterEqual(item["percent"], 50)
        self.assertLessEqual(item["percent"], 94)

    def test_stage_12_is_not_treated_as_frame_progress_for_eta(self):
        queue = TaskQueue()
        queue._start_next = lambda: None
        queue._heartbeat_timer.stop()
        queue.enqueue(["C:/tmp/fake.png"], EFFECTS[0], "1080p", "C:/tmp/output")
        item = queue.items[0]
        item.update({
            "status": "制作中",
            "started_at": time.monotonic() - 100.0,
            "last_progress_at": time.monotonic(),
            "reported_percent": 12,
            "percent": 12,
            "estimated_seconds": 300.0,
            "estimated_render_seconds": 260.0,
        })
        queue._heartbeat()
        # 12% 是渲染结束/门禁阶段事件，不能按 12% 帧进度外推出数小时。
        self.assertLess(item["eta_seconds"], 250.0)

    def test_success_records_duration_sample_for_next_eta(self):
        queue = TaskQueue()
        queue._start_next = lambda: None
        queue._heartbeat_timer.stop()
        queue.enqueue(["C:/tmp/fake.png"], EFFECTS[0], "1080p", "C:/tmp/output")
        item = queue.items[0]
        item["started_at"] = time.monotonic() - 120.0
        queue._on_succeeded(item["job_id"], {"output": "C:/tmp/out.mp4"})
        sample_key = f"{EFFECTS[0]['id']}:1080p"
        self.assertEqual(len(queue._duration_samples[sample_key]), 1)
        self.assertAlmostEqual(queue._duration_samples[sample_key][0], 120.0, delta=1.0)

    def test_category_page_shows_single_image_time_estimate(self):
        page = self.window.category_page
        page.set_resolution_key("1080p")
        page.set_category("推荐特效")
        app.processEvents()
        self.assertTrue(page.time_estimate_label.text())
        self.assertIn("预计", page.time_estimate_label.text())

    def test_queue_page_formats_elapsed_and_eta(self):
        item = {
            "status": "制作中",
            "started_at": time.monotonic() - 65.0,
            "eta_seconds": 125.0,
        }
        text = self.window.queue_page._timing_text(item)
        self.assertIn("已用 1 分 5 秒", text)
        self.assertIn("预计剩余 2 分 5 秒", text)

    def test_queue_active_stage_is_translated_in_english(self):
        i18n.set_language("en")
        try:
            item = {
                "status": "制作中",
                "stage": "正在制作动画（128/480）",
                "percent": 34,
                "effect": {"name": "游丝弧带层次扫光-八秒版"},
                "started_at": time.monotonic() - 65.0,
                "elapsed_seconds": 65.0,
                "eta_seconds": 125.0,
            }
            text = self.window.queue_page._stage_text(item)
            self.assertIn("Rendering animation (128/480)", text)
            self.assertIn("Elapsed 1 min 5 sec", text)
            self.assertNotIn("正在制作动画", text)
            self.assertNotIn("已用", text)
            status_text = self.window._queue_status_text(item)
            self.assertIn("Rendering animation (128/480)", status_text)
            self.assertIn("(34%)", status_text)
            self.assertNotIn("：", status_text)
        finally:
            i18n.set_language("zh")


if __name__ == "__main__":
    unittest.main()
