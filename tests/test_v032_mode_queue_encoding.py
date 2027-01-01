# -*- coding: utf-8 -*-
from __future__ import annotations

import contextlib
import io
import json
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

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from wallpaper_studio.app import MainWindow, QueuePage
from wallpaper_studio import legacy_worker
from wallpaper_studio.tasks import TaskQueue, decode_process_line

app = QApplication.instance() or QApplication([])


class V032ModeQueueEncodingTests(unittest.TestCase):
    def test_process_output_decodes_utf8_and_gbk(self):
        utf8_bytes = "渲染动画帧 40/300".encode("utf-8")
        gbk_bytes = "渲染动画帧 40/300".encode("gb18030")
        self.assertEqual(decode_process_line(utf8_bytes), "渲染动画帧 40/300")
        self.assertEqual(decode_process_line(gbk_bytes), "渲染动画帧 40/300")
        self.assertEqual(decode_process_line("已经是字符串"), "已经是字符串")

    def test_worker_progress_protocol_is_ascii_escaped(self):
        old_usable = legacy_worker._STDOUT_USABLE
        legacy_worker._STDOUT_USABLE = True
        buffer = io.StringIO()
        try:
            with contextlib.redirect_stdout(buffer):
                legacy_worker.emit_progress(40, "渲染动画帧 40/300")
        finally:
            legacy_worker._STDOUT_USABLE = old_usable

        line = buffer.getvalue().strip()
        self.assertTrue(line.startswith("PROGRESS "))
        self.assertTrue(all(ord(ch) < 128 for ch in line))
        payload = json.loads(line.split(" ", 1)[1])
        self.assertEqual(payload["percent"], 40)
        self.assertEqual(payload["stage"], "渲染动画帧 40/300")

    def test_single_and_batch_modes_are_separated(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            tmp = Path(temp_dir)
            image_paths = []
            for index in range(3):
                image = QImage(16, 16, QImage.Format_RGB32)
                image.fill(Qt.white)
                path = tmp / f"image-{index}.png"
                self.assertTrue(image.save(str(path)))
                image_paths.append(str(path))

            window = MainWindow()
            try:
                home = window.home
                self.assertEqual(home.add_images([image_paths[0]], "single"), 1)
                self.assertEqual(home.single_paths(), [str(Path(image_paths[0]).resolve())])
                self.assertEqual(home.batch_paths(), [])
                self.assertEqual(home.active_mode(), "single")

                self.assertEqual(home.add_images(image_paths[1:], "batch"), 2)
                self.assertEqual(home.batch_paths(), [str(Path(p).resolve()) for p in image_paths[1:]])
                self.assertEqual(home.single_paths(), [str(Path(image_paths[0]).resolve())])
                self.assertEqual(home.active_mode(), "batch")
                self.assertEqual(len(home.image_paths()), 2)

                home.set_mode("single")
                self.assertEqual(home.image_paths(), [str(Path(image_paths[0]).resolve())])
                home.set_mode("batch")
                self.assertEqual(len(home.image_paths()), 2)
            finally:
                window.close()

    def test_queue_page_shows_type_progress_and_retry_failed(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            tmp = Path(temp_dir)
            effect = {"id": "test-effect", "name": "测试效果", "category": "推荐特效"}
            queue = TaskQueue()
            queue._start_next = lambda: None
            queue.enqueue(
                [str(tmp / "a.png"), str(tmp / "b.png")],
                effect,
                "1080p",
                str(tmp),
                mode="batch",
            )
            page = QueuePage(queue)
            try:
                self.assertEqual(page.table.rowCount(), 2)
                self.assertEqual(page.table.item(0, 1).text(), "批量")
                self.assertEqual(page.table.item(1, 1).text(), "批量")

                first = queue.items[0]
                first.update(status="制作中", percent=42, stage="正在制作动画 42/100")
                queue.queue_changed.emit()
                app.processEvents()
                self.assertEqual(page._progress_bars[first["job_id"]].value(), 42)
                self.assertEqual(page._stage_labels[first["job_id"]].text(), "正在制作动画 42/100")
                self.assertEqual(page.stat_values["running"].text(), "1")

                second = queue.items[1]
                second.update(status="失败", percent=18, stage="制作中断", error="模拟失败原因")
                queue.queue_changed.emit()
                app.processEvents()
                self.assertTrue(page.retry_failed_btn.isEnabled())
                self.assertEqual(page.stat_values["failed"].text(), "1")

                retried = queue.retry_failed()
                self.assertEqual(retried, 1)
                self.assertEqual(queue.items[1]["status"], "等待中")
                self.assertEqual(queue.items[1]["error"], "")
            finally:
                page.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
