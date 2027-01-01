# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import sys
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

from PySide6.QtWidgets import QApplication

from wallpaper_studio import i18n
from wallpaper_studio.app import MainWindow
from wallpaper_studio.catalog import VERSION

app = QApplication.instance() or QApplication([])


class V0313StartupLazyTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.window = MainWindow()
        self.window._migration_timer.stop()

    def tearDown(self):
        self.window.queue.items.clear()
        self.window.close()
        i18n.set_language("zh")

    def test_version_is_v0313(self):
        self.assertEqual(VERSION, "0.53")

    def test_first_window_defers_heavy_pages_but_keeps_home_controls(self):
        home = self.window.home
        self.assertEqual(self.window.stack.count(), 1)
        self.assertIsNotNone(home.output_edit)
        self.assertIsNone(self.window._batch_page)
        self.assertIsNone(self.window._category_page)
        self.assertIsNone(self.window._queue_page)
        self.assertIsNone(self.window._history_page)

        home.set_output_dir(r"D:\静图变动图\成品")
        self.assertEqual(home.output_dir_text(), r"D:\静图变动图\成品")
        self.assertEqual(home.output_edit.text(), r"D:\静图变动图\成品")

    def test_queue_update_before_page_open_does_not_build_table(self):
        self.window._queue_changed()
        self.assertIsNone(self.window._queue_page)
        self.assertEqual(self.window.stack.count(), 1)

    def test_category_page_keeps_search_box_when_created(self):
        page = self.window.category_page
        self.assertIsNotNone(page.search)
        self.assertEqual(page.search.placeholderText(), "搜索效果名称或标签…")

    def test_lazy_pages_can_be_opened_and_retranslated(self):
        batch = self.window.batch_page
        category = self.window.category_page
        queue = self.window.queue_page
        history = self.window.history_page

        self.assertEqual(self.window.stack.count(), 5)
        self.assertIs(self.window.stack.widget(1), batch)
        self.assertIs(self.window.stack.widget(2), category)
        self.assertIs(self.window.stack.widget(3), queue)
        self.assertIs(self.window.stack.widget(4), history)

        i18n.set_language("en")
        self.window._retranslate_existing_pages()
        self.assertIn("Search", category.search.placeholderText())
        self.assertEqual(queue.table.columnCount(), 7)
        self.assertEqual(history.table.columnCount(), 6)


if __name__ == "__main__":
    unittest.main()
