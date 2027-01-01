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

try:
    from tests import _test_env  # noqa: F401
except ImportError:
    import _test_env  # noqa: F401

from PySide6.QtWidgets import QApplication

from wallpaper_studio import i18n
from wallpaper_studio.app import (
    MainWindow,
    configure_application_font,
    get_font_profile,
)
from wallpaper_studio.store import DEFAULT_SETTINGS

app = QApplication.instance() or QApplication([])


class V077TraditionalFontAndBottomBarTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.window = MainWindow({**DEFAULT_SETTINGS, "language": "zh"})
        self.window._migration_timer.stop()
        timer = getattr(self.window, "_font_coverage_timer", None)
        if timer is not None:
            timer.stop()
        self.addCleanup(self.window.close)
        self.addCleanup(self._reset_language_and_font)

    def _reset_language_and_font(self):
        i18n.set_language("zh")
        configure_application_font(app, {"font_family": "auto"})

    def test_traditional_language_normalizes_and_converts_ui_text(self):
        i18n.set_language("tw")
        self.assertEqual(i18n.language(), "zh-TW")
        self.assertEqual(i18n.tr("开始制作"), "開始製作")
        self.assertEqual(i18n.tr("默认字体"), "預設字體")
        self.assertEqual(i18n.tr("广告位待租"), "廣告位待租")
        self.assertEqual(i18n.tr_category("推荐特效"), "推薦特效")

        i18n.set_language("zh-HK")
        self.assertEqual(i18n.language(), "zh-TW")

    def test_visible_font_names_and_hidden_traditional_profile(self):
        ids = [
            self.window.font_combo.itemData(index)
            for index in range(self.window.font_combo.count())
        ]
        self.assertNotIn("yan_kai_traditional", ids)
        self.assertNotIn("zcool_kuaile", ids)
        self.assertNotIn("tielan", ids)
        greatwall_index = self.window.font_combo.findData("greatwall_caiyun_tc")
        self.assertEqual(self.window.font_combo.itemText(greatwall_index), "長城彩雲體繁")
        self.assertEqual(
            get_font_profile("yan_kai_traditional")["label_zh"],
            "顏體楷書繁體",
        )

    def test_traditional_button_applies_hidden_yan_font_and_translates_ads(self):
        self.window.open_category("推荐特效")
        page = self.window.category_page
        self.assertFalse(self.window.traditional_btn.isChecked())

        self.window.traditional_btn.click()
        app.processEvents()

        self.assertEqual(i18n.language(), "zh-TW")
        self.assertTrue(self.window.traditional_btn.isChecked())
        self.assertEqual(self.window.traditional_btn.text(), "简体")
        self.assertEqual(self.window.settings["language"], "zh-TW")
        self.assertEqual(self.window.settings["font_family"], "yan_kai_traditional")
        self.assertEqual(self.window.font_combo.currentData(), "yan_kai_traditional")
        yan_index = self.window.font_combo.findData("yan_kai_traditional")
        self.assertGreaterEqual(yan_index, 0)
        self.assertTrue(self.window.font_combo.view().isRowHidden(yan_index))
        self.assertEqual(
            [label.text() for label in page.ad_slot_labels],
            ["廣告位待租", "廣告位待租"],
        )
        self.assertIn("開始製作", page.enqueue_btn.text())
        self.assertIn("預計", page.time_estimate_label.text())

        # 再点一次繁体按钮回到简体，并恢复进入繁体前的默认字体。
        self.window.traditional_btn.click()
        app.processEvents()
        self.assertEqual(i18n.language(), "zh")
        self.assertFalse(self.window.traditional_btn.isChecked())
        self.assertEqual(self.window.traditional_btn.text(), "繁體")
        self.assertEqual(self.window.settings["font_family"], "auto")
        self.assertEqual(
            [label.text() for label in page.ad_slot_labels],
            ["广告位待租", "广告位待租"],
        )

    def test_manual_font_choice_in_traditional_mode_is_preserved_on_exit(self):
        self.window.traditional_btn.click()
        app.processEvents()
        index = self.window.font_combo.findData("douyin")
        self.assertGreaterEqual(index, 0)
        self.window.font_combo.setCurrentIndex(index)
        self.window._on_font_changed(index)
        app.processEvents()
        self.assertEqual(self.window.settings["font_family"], "douyin")
        self.assertTrue(self.window._traditional_font_manual)

        self.window.traditional_btn.click()
        app.processEvents()
        self.assertEqual(i18n.language(), "zh")
        self.assertEqual(self.window.settings["font_family"], "douyin")

    def test_font_switch_propagates_family_to_existing_widgets(self):
        self.window.open_category("推荐特效")
        page = self.window.category_page
        self.window._apply_font_choice("douyin")
        app.processEvents()

        expected_family = "DouyinSans"
        self.assertIn(expected_family, page.search.font().families())
        self.assertIn(expected_family, page.enqueue_btn.font().families())
        self.assertIn(expected_family, page.time_estimate_label.font().families())

    def test_bottom_bar_keeps_two_ad_slots_and_eta_beside_primary_action(self):
        self.window.open_category("推荐特效")
        page = self.window.category_page
        self.window.resize(1280, 720)
        self.window.show()
        app.processEvents()
        self.assertEqual(page.info_box.maximumHeight(), 56)
        self.assertEqual(len(page.ad_slots), 2)
        self.assertTrue(all(slot.isVisibleTo(page.info_box) for slot in page.ad_slots))
        self.assertTrue(page.name_label.isHidden())
        self.assertFalse(page.time_estimate_label.isHidden())
        self.assertLessEqual(
            page.enqueue_btn.x() + page.enqueue_btn.width(),
            page.time_estimate_label.x() + 1,
        )
        self.assertLessEqual(
            page.time_estimate_label.x() + page.time_estimate_label.width(),
            page.preview.play_pause_btn.x() + 1,
        )

    def test_english_mode_translates_ad_slots_and_keeps_traditional_button(self):
        self.window.open_category("推荐特效")
        self.window._toggle_language()
        app.processEvents()
        page = self.window.category_page
        self.assertEqual(
            [label.text() for label in page.ad_slot_labels],
            ["Ad slot available", "Ad slot available"],
        )
        self.assertEqual(self.window.traditional_btn.text(), "繁體")
        self.assertFalse(self.window.traditional_btn.isChecked())

    def test_menu_sources_survive_traditional_roundtrip_to_english(self):
        self.window._set_language("zh-TW")
        app.processEvents()
        self.window._set_language("zh")
        app.processEvents()
        self.window._toggle_language()
        app.processEvents()

        menu_texts = [action.text() for action in self.window.menu_bar.actions()]
        self.assertIn("File", menu_texts)
        self.assertIn("View", menu_texts)
        self.assertIn("Tools", menu_texts)
        self.assertIn("Wallpapers", menu_texts)
        self.assertIn("Help", menu_texts)
        self.assertNotIn("視圖", menu_texts)
        self.assertNotIn("壁紙素材", menu_texts)
        self.assertNotIn("幫助", menu_texts)


if __name__ == "__main__":
    unittest.main(verbosity=2)
