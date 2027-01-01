# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtMultimedia import QMediaPlayer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from wallpaper_studio.app import CategoryPage, PreviewPlayer  # noqa: E402
from wallpaper_studio.catalog import CATEGORIES  # noqa: E402

app = QApplication.instance() or QApplication([])


class V034PreviewRandomTests(unittest.TestCase):
    def test_preview_loops_and_pause_button_state(self):
        preview = PreviewPlayer()
        try:
            self.assertEqual(preview.player.loops(), QMediaPlayer.Loops.Infinite)
            self.assertFalse(preview.play_pause_btn.isEnabled())

            preview._playback_state_changed(QMediaPlayer.PlaybackState.PlayingState)
            self.assertEqual(preview.play_pause_btn.text(), "暂停预览")
            self.assertTrue(preview.play_pause_btn.isEnabled())

            preview._playback_state_changed(QMediaPlayer.PlaybackState.PausedState)
            self.assertEqual(preview.play_pause_btn.text(), "继续播放")
            self.assertTrue(preview.play_pause_btn.isEnabled())

            preview._preview_available = True
            preview._playback_state_changed(QMediaPlayer.PlaybackState.StoppedState)
            self.assertEqual(preview.play_pause_btn.text(), "播放预览")
        finally:
            preview.close()

    def test_random_button_replaces_external_preview_and_enqueues(self):
        page = CategoryPage()
        emitted = []
        page.enqueue_requested.connect(lambda effect: emitted.append(effect))
        try:
            category = CATEGORIES[0]
            page.set_category(category)
            app.processEvents()

            self.assertEqual(page.random_btn.text(), "随机选择一个效果生成")
            self.assertFalse(hasattr(page, "open_preview_btn"))
            self.assertNotIn("打开预览视频", page.random_btn.text())
            self.assertNotIn("打开预览视频", page.enqueue_btn.text())

            first_id = page.effects[0]["id"]
            with patch("wallpaper_studio.app.random.choice", side_effect=lambda choices: choices[0]):
                page._random_enqueue()

            self.assertEqual(len(emitted), 1)
            self.assertEqual(emitted[0]["category"], category)
            self.assertEqual(page.current_effect["id"], emitted[0]["id"])
            self.assertNotEqual(emitted[0]["id"], first_id)
            self.assertEqual(page.effect_list.currentItem().data(Qt.UserRole), emitted[0]["id"])

            page.search.setText("肯定不存在的效果关键词_xyz")
            app.processEvents()
            self.assertEqual(page.visible_effects, [])
            before = len(emitted)
            page._random_enqueue()
            self.assertEqual(len(emitted), before)
        finally:
            page.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
