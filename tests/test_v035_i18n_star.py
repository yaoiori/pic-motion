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

try:  # 兼容 python -m unittest discover -s tests 与 tests. 包路径两种方式
    from tests import _test_env  # noqa: F401
except ImportError:
    import _test_env  # noqa: F401

from PySide6.QtWidgets import QApplication  # noqa: E402

from wallpaper_studio import i18n  # noqa: E402
from wallpaper_studio.app import MainWindow  # noqa: E402
from wallpaper_studio.catalog import AUTHOR, VERSION  # noqa: E402

app = QApplication.instance() or QApplication([])


class I18nStarBannerTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.window = MainWindow()

    def tearDown(self):
        # 测试用的假任务不能触发退出确认框；清空后再关闭，避免无界面测试阻塞。
        self.window.queue.items.clear()
        self.window.close()
        i18n.set_language("zh")

    def test_language_toggle_translates_core_ui_and_persists(self):
        self.assertEqual(self.window.language_btn.text(), "English")
        self.assertEqual(self.window.home.single_choose_btn.text(), "选择图片")

        with patch("wallpaper_studio.app.save_settings") as save_settings:
            self.window._toggle_language()

        self.assertEqual(i18n.language(), "en")
        self.assertEqual(self.window.language_btn.text(), "中文")
        self.assertEqual(self.window.home.single_choose_btn.text(), "Choose image")
        self.assertEqual(self.window.menu_bar.actions()[0].text(), "File")
        save_settings.assert_called_once()

        with patch("wallpaper_studio.app.save_settings"):
            self.window._toggle_language()
        self.assertEqual(i18n.language(), "zh")
        self.assertEqual(self.window.home.single_choose_btn.text(), "选择图片")

    def test_english_category_names_and_search(self):
        with patch("wallpaper_studio.app.save_settings"):
            self.window._toggle_language()
        self.window.open_category("块状吸附还原")
        self.assertEqual(self.window.category_page.effect_list.item(0).text(), "Step Restore 10s")

        self.window.category_page.search.setText("block")
        self.assertGreaterEqual(self.window.category_page.effect_list.count(), 1)
        self.window.category_page.search.setText("")

    def test_help_and_update_dialog_text_translate(self):
        i18n.set_language("en")
        usage = i18n.tr(
            f"<b>壁纸动效 Wallpaper Motion v{VERSION}</b><br>"
            "1. 首页默认是“单文件制作”。"
        )
        about = i18n.tr(
            f"<b>壁纸动效 Wallpaper Motion</b><br>"
            f"版本：v{VERSION}<br>作者：{AUTHOR}"
        )
        latest = i18n.tr(f"当前已是最新版本 v{VERSION}。")
        self.assertIn("Single file", usage)
        self.assertIn("Author:", about)
        self.assertEqual(latest, f"You are already using the latest version v{VERSION}.")

    def test_table_headers_translate_and_history_paths_remain_exact(self):
        fake_history = [{
            "time": "2026-12-27 10:00:00",
            "effect_name": "流体波纹色散版",
            "resolution": "1080p",
            "source_image": "C:/tmp/微信图片_示例.png",
            "status": "success",
            "output": "C:/输出/流体波纹色散版_示例/流体波纹色散版.mp4",
        }]
        with patch("wallpaper_studio.app.load_history", return_value=fake_history), \
                patch("wallpaper_studio.app.save_settings"):
            self.window.history_page.refresh()
            self.window._toggle_language()

        queue_headers = [
            self.window.queue_page.table.horizontalHeaderItem(c).text()
            for c in range(self.window.queue_page.table.columnCount())
        ]
        history_headers = [
            self.window.history_page.table.horizontalHeaderItem(c).text()
            for c in range(self.window.history_page.table.columnCount())
        ]
        self.assertIn("Status", queue_headers)
        self.assertIn("Progress / Stage", queue_headers)
        self.assertEqual(history_headers[:6], [
            "Time", "Effect", "Resolution", "Source image", "Status", "Output path"
        ])

        table = self.window.history_page.table
        self.assertEqual(table.item(0, 1).text(), "Fluid Wave Chromatic Dispersion")
        self.assertEqual(table.item(0, 4).text(), "Completed")
        self.assertEqual(table.item(0, 3).text(), "微信图片_示例.png")
        self.assertEqual(table.item(0, 5).text(), "C:/输出/流体波纹色散版_示例/流体波纹色散版.mp4")

    def test_star_banner_shows_only_for_active_queue_and_opens_author_github(self):
        self.assertTrue(self.window.star_banner.isHidden())

        self.window.queue.items.append({
            "job_id": "test-job-1",
            "status": "制作中",
            "effect": {"id": "assemble-full-restore", "name": "块状逐级吸附还原版"},
            "image": "C:/tmp/example.png",
            "resolution": "1080p",
            "percent": 12,
            "stage": "正在制作动画（1/10）",
            "mode": "single",
            "result": {},
        })
        self.window._update_star_banner()
        self.assertFalse(self.window.star_banner.isHidden())
        self.assertIn("来 GitHub", self.window.star_label.text())

        with patch("wallpaper_studio.app.open_url") as open_url:
            self.window.star_btn.click()
        open_url.assert_called_once_with(AUTHOR)

        with patch("wallpaper_studio.app.save_settings"):
            self.window._toggle_language()
        self.assertIn("Please star me on GitHub", self.window.star_label.text())
        self.assertEqual(self.window.star_btn.text(), "Open GitHub")


if __name__ == "__main__":
    unittest.main()
