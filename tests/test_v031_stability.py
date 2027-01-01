# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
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

from PySide6.QtGui import QAction  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication, QCheckBox, QComboBox, QLabel, QLineEdit, QListWidget,
    QPushButton, QRadioButton, QTableWidget, QTextEdit, QToolButton,
)

from wallpaper_studio import diagnostics, store  # noqa: E402
from wallpaper_studio.catalog import CATEGORIES, EFFECTS, RESOLUTIONS, categories_with_effects  # noqa: E402
from wallpaper_studio.app import MainWindow  # noqa: E402
from wallpaper_studio.tasks import RenderTask, TaskQueue  # noqa: E402

app = QApplication.instance() or QApplication([])

UI_FORBIDDEN = [
    "cbr", "码率", "kbps", "hevc", "h.265", "hvc1", "fps", "帧率",
    "1600", "1350", "1100", "1000", "yuv420p", "音轨", "nvenc",
    "x265", "gpu", "编码", "ffmpeg", "ffprobe", "60帧", "60fps",
]


def collect_visible_texts(root):
    texts = [root.windowTitle()]
    widget_types = (
        QLabel, QPushButton, QRadioButton, QCheckBox, QToolButton,
        QLineEdit, QTextEdit, QComboBox, QAction,
    )
    for widget_type in widget_types:
        for widget in root.findChildren(widget_type):
            for attr in ("text", "placeholderText", "toolTip", "statusTip", "whatsThis"):
                getter = getattr(widget, attr, None)
                if callable(getter):
                    try:
                        value = getter()
                    except Exception:
                        value = ""
                    if value:
                        texts.append(str(value))

    for table in root.findChildren(QTableWidget):
        for row in range(table.rowCount()):
            for col in range(table.columnCount()):
                item = table.item(row, col)
                if item:
                    texts.append(item.text())

    for list_widget in root.findChildren(QListWidget):
        for row in range(list_widget.count()):
            item = list_widget.item(row)
            if item:
                texts.append(item.text())
                texts.append(item.toolTip())

    return [text for text in texts if text]


class V031StabilityTests(unittest.TestCase):
    def test_catalog_has_25_effects_and_7_categories(self):
        self.assertEqual(len(CATEGORIES), 7)
        self.assertEqual(len(EFFECTS), 25)
        grouped = categories_with_effects()
        self.assertEqual(len(grouped), 7)
        self.assertEqual(sum(item["count"] for item in grouped), 25)
        self.assertEqual({item["name"] for item in grouped}, set(CATEGORIES))
        for effect in EFFECTS:
            self.assertTrue(effect["id"] and effect["name"] and effect["category"])
            self.assertIn(effect["category"], CATEGORIES)
            self.assertTrue(effect.get("preview_source"))
            engine = effect.get("engine") or {}
            self.assertTrue(engine.get("script") or engine.get("adapter"))
        self.assertEqual(
            set(RESOLUTIONS),
            {"1080p", "720p", "1080p_4x3", "720p_4x3"},
        )
        self.assertGreaterEqual(RESOLUTIONS["1080p"]["floor_kbps"], 1350)
        self.assertGreaterEqual(RESOLUTIONS["720p"]["floor_kbps"], 1000)
        self.assertEqual(RESOLUTIONS["1080p_4x3"]["width"], 1440)
        self.assertEqual(RESOLUTIONS["1080p_4x3"]["height"], 1080)
        self.assertEqual(RESOLUTIONS["720p_4x3"]["width"], 960)
        self.assertEqual(RESOLUTIONS["720p_4x3"]["height"], 720)

    def test_settings_and_history_atomic_write(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            tmp = Path(temp_dir)
            settings_path = tmp / "settings.json"
            history_path = tmp / "history.json"
            with patch.object(store, "settings_file", return_value=settings_path), \
                    patch.object(store, "history_file", return_value=history_path):
                store.save_settings({"resolution": "720p", "output_dir": str(tmp)})
                self.assertEqual(store.load_settings()["resolution"], "720p")

                store.append_history({"effect_name": "效果A", "status": "success"})
                store.append_history({"effect_name": "效果B", "status": "success"})
                history = store.load_history()
                self.assertEqual([item["effect_name"] for item in history], ["效果B", "效果A"])
                self.assertEqual(list(tmp.glob(".*.tmp")), [])

    def test_queue_pause_remove_clear_and_retry(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            tmp = Path(temp_dir)
            queue = TaskQueue()
            queue._start_next = lambda: None  # 测试状态机，不启动真实渲染线程
            effect = {"id": "test-effect", "name": "测试效果", "category": "推荐特效"}
            ids = queue.enqueue(
                [str(tmp / "a.png"), str(tmp / "b.png")],
                effect,
                "1080p",
                str(tmp),
            )
            self.assertEqual(len(ids), 2)
            self.assertTrue(all(item["status"] == "等待中" for item in queue.items))

            self.assertTrue(queue.remove_item(ids[0]))
            self.assertEqual(len(queue.items), 1)

            queue.items[0]["status"] = "失败"
            queue.items[0]["error"] = "test failure"
            queue.clear_finished()
            self.assertEqual(len(queue.items), 1)
            self.assertEqual(queue.items[0]["status"], "失败")

            self.assertTrue(queue.retry_job(ids[1]))
            self.assertEqual(queue.items[0]["status"], "等待中")
            self.assertEqual(queue.items[0]["error"], "")
            self.assertFalse(queue.paused)

            queue.pause_queue()
            self.assertTrue(queue.paused)
            queue.toggle_pause()
            self.assertFalse(queue.paused)

    def test_cancel_kills_process_tree(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            tmp = Path(temp_dir)
            effect = {"id": "test-effect", "name": "测试效果", "category": "推荐特效"}
            task = RenderTask(
                "cancel-test",
                str(tmp / "a.png"),
                effect,
                "1080p",
                str(tmp),
            )
            process = subprocess.Popen(
                ["cmd.exe", "/c", "ping -n 30 127.0.0.1"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=0x08000000,
            )
            task._process = process
            task.cancel()
            self.assertIsNotNone(process.wait(timeout=10))
            self.assertTrue(task._cancel_requested)

    def test_main_window_and_queue_controls_build(self):
        window = MainWindow()
        try:
            for category in CATEGORIES:
                window.open_category(category)
                app.processEvents()
            window.stack.setCurrentWidget(window.queue_page)
            app.processEvents()
            self.assertIn("暂停队列", window.queue_page.pause_btn.text())
            self.assertFalse(window.queue_page.retry_btn.isEnabled())
            self.assertFalse(window.queue_page.remove_btn.isEnabled())
            self.assertFalse(window.queue_page.cancel_btn.isEnabled())
        finally:
            window.close()

    def test_visible_ui_does_not_expose_internal_production_settings(self):
        window = MainWindow()
        texts = []
        try:
            texts.extend(collect_visible_texts(window))
            for category in CATEGORIES:
                window.open_category(category)
                page = window.category_page
                for row in range(page.effect_list.count()):
                    page.effect_list.setCurrentRow(row)
                    app.processEvents()
                    texts.extend(collect_visible_texts(page))
            for page in (window.home, window.queue_page, window.history_page):
                window.stack.setCurrentWidget(page)
                app.processEvents()
                texts.extend(collect_visible_texts(page))
        finally:
            window.close()

        joined = "\n".join(texts).lower()
        violations = [word for word in UI_FORBIDDEN if word in joined]
        self.assertEqual(violations, [], f"界面出现内部制作参数：{violations}")
        self.assertIn("1080p", joined)
        self.assertIn("720p", joined)

    def test_diagnostic_bundle_contains_logs_and_sanitizes_home(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            tmp = Path(temp_dir)
            data_dir = tmp / "appdata"
            logs = data_dir / "logs"
            logs.mkdir(parents=True)
            (data_dir / "settings.json").write_text(
                f'{{"output_dir": "{Path.home()}"}}', encoding="utf-8"
            )
            (data_dir / "history.json").write_text("[]", encoding="utf-8")
            (logs / "latest-ffmpeg.log").write_text(
                f"path={Path.home()}\\Videos", encoding="utf-8"
            )

            with patch.object(diagnostics, "app_data_dir", return_value=data_dir), \
                    patch.object(diagnostics, "logs_dir", return_value=logs):
                bundle = tmp / "diagnostics.zip"
                diagnostics.export_diagnostic_bundle(bundle)

            self.assertTrue(bundle.exists())
            with zipfile.ZipFile(bundle) as archive:
                names = set(archive.namelist())
                self.assertIn("app_info.json", names)
                self.assertIn("data/settings.json", names)
                self.assertIn("logs/latest-ffmpeg.log", names)
                settings_text = archive.read("data/settings.json").decode("utf-8")
                log_text = archive.read("logs/latest-ffmpeg.log").decode("utf-8")
                self.assertNotIn(str(Path.home()), settings_text)
                self.assertNotIn(str(Path.home()), log_text)
                self.assertIn("%USERPROFILE%", settings_text)
                self.assertIn("%USERPROFILE%", log_text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
