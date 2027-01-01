# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import os
import sys
import tempfile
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

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

from wallpaper_studio import app as app_module
from wallpaper_studio import i18n
from wallpaper_studio.app import (
    FONT_SIZE_SCALE_PX,
    STYLE_QSS,
    ElidedLabel,
    MainWindow,
    format_duration_human,
    font_supports_ui_text,
    get_font_profile,
    scale_qss_font_sizes,
)
from wallpaper_studio.store import DEFAULT_SETTINGS

app = QApplication.instance() or QApplication([])


class V075FontAndBottomBarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.settings = {**DEFAULT_SETTINGS, "language": "zh"}

    def setUp(self):
        self.window = MainWindow(self.settings)
        self.window._migration_timer.stop()
        font_timer = getattr(self.window, "_font_coverage_timer", None)
        if font_timer is not None:
            font_timer.stop()
        self.addCleanup(self.window.close)

    def test_global_qss_font_sizes_are_scaled_up(self):
        self.assertEqual(FONT_SIZE_SCALE_PX, 3)
        self.assertEqual(scale_qss_font_sizes("font-size: 14px;"), "font-size: 17px;")
        scaled = scale_qss_font_sizes(STYLE_QSS)
        self.assertIn("QWidget { font-size: 19px;", scaled)
        self.assertIn("QLabel#Title { font-size: 33px;", scaled)
        self.assertIn("QFrame#DescBox QPushButton#Primary", scaled)
        self.assertIn("font-size: 19px;", scaled)

    def test_font_label_removed_but_visible_font_candidates_remain(self):
        self.assertFalse(hasattr(self.window, "font_label"))
        ids = [self.window.font_combo.itemData(i) for i in range(self.window.font_combo.count())]
        self.assertEqual(
            ids,
            ["auto", "douyin", "alibaba", "sourcehan", "greatwall_caiyun_tc"],
        )
        self.assertEqual(self.window.font_combo.itemText(0), "默认字体")
        # 颜体保留给繁体模式自动应用，但不在简体/英文下拉框中暴露。
        self.assertEqual(get_font_profile("yan_kai_traditional")["label_zh"], "顏體楷書繁體")
        self.assertEqual(self.window.font_combo.findData("yan_kai_traditional"), -1)

    def test_font_coverage_audit_is_deferred_to_first_popup(self):
        self.assertFalse(hasattr(self.window, "_font_coverage_timer"))
        self.window.font_combo.popup_about_to_show.emit()
        timer = getattr(self.window, "_font_coverage_timer", None)
        self.assertIsNotNone(timer)
        self.assertTrue(timer.isActive())
        timer.stop()

    def test_font_coverage_cache_returns_cached_result_without_raw_font(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            font_file = root / "sample.ttf"
            font_file.write_bytes(b"not-a-real-font-but-exists")
            cache_file = root / "font-coverage-cache.json"
            profile = {**get_font_profile("yan_kai_traditional"), "file_names": ("sample.ttf",)}
            with patch.object(app_module, "system_font_path", return_value=font_file), \
                 patch.object(app, "platformName", return_value="windows"), \
                 patch.object(app_module, "_FONT_COVERAGE_CACHE_PATH", cache_file), \
                 patch.dict(app_module._UI_FONT_COVERAGE_CACHE, {}, clear=True), \
                 patch.object(app_module, "QRawFont", side_effect=AssertionError("不应在缓存命中时读取字体")):
                key = app_module._font_coverage_cache_key(profile)
                self.assertIsNotNone(key)
                app_module._UI_FONT_COVERAGE_CACHE[key] = True
                app_module._save_font_coverage_cache()
                self.assertTrue(cache_file.exists())
                self.assertEqual(json.loads(cache_file.read_text(encoding="utf-8"))[key], True)
                self.assertTrue(font_supports_ui_text(profile, probe=False))

    def test_wallpaper_menu_is_between_tools_and_help_without_top_button(self):
        self.assertFalse(hasattr(self.window, "wallpaper_btn"))
        actions = self.window.menu_bar.actions()
        titles = [action.text() for action in actions]
        self.assertEqual(titles.index("工具") + 1, titles.index("壁纸素材"))
        self.assertEqual(titles.index("壁纸素材") + 1, titles.index("帮助"))
        self.assertEqual(
            [action.text() for action in self.window.wallpaper_menu.actions()],
            ["查看更多壁纸", "打包下载"],
        )

    def test_font_family_is_applied_by_qfont_without_qss_reparse(self):
        stylesheet = app_module.build_application_stylesheet(
            "Microsoft YaHei UI", ["Segoe UI"]
        )
        self.assertNotIn("font-family:", stylesheet)

        font = app_module.configure_application_font(app, {"font_family": "auto"})
        self.assertTrue(font.families())
        self.assertNotIn("font-family:", app.styleSheet())

    def test_font_switch_does_not_rebuild_global_stylesheet(self):
        with patch.object(app, "setStyleSheet") as set_stylesheet:
            self.window._on_font_changed(0)
        set_stylesheet.assert_not_called()

    def test_decorative_font_switch_shows_and_closes_loading_overlay(self):
        with patch.object(app_module, "font_supports_ui_text", return_value=True), \
             patch.object(app_module, "resolve_font_family", return_value="Yan Kai TC"), \
             patch.object(app_module, "ensure_font_loaded"), \
             patch.object(
                 app_module,
                 "application_font_families",
                 return_value=["Yan Kai TC", "Microsoft YaHei UI"],
             ):
            applied = self.window._apply_font_choice("yan_kai_traditional")

        self.assertTrue(applied)
        overlay = self.window._font_loading_overlay
        self.assertIsNotNone(overlay)
        self.assertFalse(overlay.isVisible())
        self.assertEqual(self.window.settings["font_family"], "yan_kai_traditional")

    def test_english_bottom_bar_labels_are_short_enough_for_1280_width(self):
        original_language = i18n.language()
        try:
            i18n.set_language("en")
            self.assertEqual(i18n.tr("暂停预览"), "Pause")
            self.assertEqual(i18n.tr("继续播放"), "Resume")
            self.assertEqual(i18n.tr("随机选择一个效果生成"), "Random effect")
            self.assertEqual(format_duration_human(404, compact=True), "6m44s")
            self.assertEqual(
                i18n.tr("预计 {time}/张").format(time="6m44s"),
                "~6m44s/image",
            )
        finally:
            i18n.set_language(original_language)

    def test_compact_time_estimate_keeps_full_reference_in_tooltip(self):
        self.window.open_category("推荐特效")
        page = self.window.category_page
        self.assertTrue(page.time_estimate_label.text())
        self.assertIn("预计", page.time_estimate_label.text())
        self.assertIn("/张", page.time_estimate_label.text())
        self.assertNotIn("仅供参考", page.time_estimate_label.text())
        self.assertIn("仅供参考", page.time_estimate_label.toolTip())

    def test_elided_label_keeps_full_text_size_hint_after_ellipsis(self):
        label = ElidedLabel()
        full_text = "Enhanced Portrait Motion 3 Extra Long Effect Name"
        label.setFont(QFont("Sans Serif", 20))
        label.setText(full_text)
        label.setMinimumWidth(160)
        label.resize(160, 32)
        label.show()
        app.processEvents()

        self.assertEqual(label.text(), full_text)
        self.assertTrue(label._elided)
        self.assertGreaterEqual(
            label.sizeHint().width(),
            label.fontMetrics().horizontalAdvance(full_text) + 4,
        )

    def test_bottom_bar_contains_ads_eta_and_playback_controls(self):
        self.window.open_category("推荐特效")
        page = self.window.category_page
        self.assertIs(page.preview.play_pause_btn.parentWidget(), page.info_box)
        self.assertIs(page.enqueue_btn.parentWidget(), page.info_box)
        self.assertIs(page.random_btn.parentWidget(), page.info_box)
        self.assertEqual(page.info_box.maximumHeight(), 56)
        self.assertGreaterEqual(page.enqueue_btn.minimumHeight(), 42)
        self.assertGreaterEqual(page.enqueue_btn.minimumWidth(), 176)
        self.assertEqual(len(page.ad_slots), 2)
        self.assertEqual([label.text() for label in page.ad_slot_labels], ["广告位待租", "广告位待租"])
        self.assertTrue(page.desc_label.isHidden())
        self.assertTrue(page.meta_label.isHidden())
        self.assertIsNone(page.desc_label.parentWidget())
        self.assertTrue(page.name_label.isHidden())

        self.window.resize(1366, 768)
        self.window.show()
        app.processEvents()
        self.assertLessEqual(page.enqueue_btn.x() + page.enqueue_btn.width(), page.time_estimate_label.x() + 1)
        self.assertLessEqual(page.time_estimate_label.x() + page.time_estimate_label.width(), page.preview.play_pause_btn.x() + 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
