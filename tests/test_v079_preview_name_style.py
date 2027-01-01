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

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from wallpaper_studio import i18n
from wallpaper_studio.app import MainWindow, format_effect_duration_short
from wallpaper_studio.catalog import CATEGORIES, EFFECTS
from wallpaper_studio.store import DEFAULT_SETTINGS

app = QApplication.instance() or QApplication([])

EXPECTED_CATEGORY_SHORT_ZH = {
    "块状吸附还原": "块状吸附",
    "粒子弧线与花瓣碎片": "粒子与花瓣",
    "人物微动与视差漂移": "微动与漂移",
    "波浪流体与轻故障": "波浪流体",
    "柔光雾霭散景": "柔雾散景",
    "多效串联综合融合": "多效串联融合",
    "推荐特效": "推荐特效",
}

EXPECTED_EFFECT_SHORT_ZH = {
    "assemble-full-restore": "逐级吸附还原",
    "orbit-glow-assemble": "轨道光粒环绕汇聚",
    "natural-restore-a": "自然还原块状汇聚",
    "natural-arc-landing-c": "弧线落地还原",
    "arc-pixel-assemble": "弧形像素汇聚",
    "radial-shatter-2x": "径向碎片扩散回收",
    "block-fluid-petal-8s": "块状流体花瓣",
    "slow-drift-fast-back-b": "慢散快收周期B",
    "parallax-depth-c": "三层视差景深漂移",
    "smooth-light-soft": "透明融合视差柔光",
    "fluid-waves-dispersion": "流体波纹色散",
    "breeze-glitch-fluid-8s": "微风故障",
    "rim-flake-bokeh-rise": "暖雾轮廓散景上浮",
    "mist-galaxy-02": "星河流萤极光",
    "bokeh-soft-mist-60": "柔雾散景低幅柔光",
    "mist-water-04": "琉璃水镜涟漪",
    "mist-neon-05": "霓虹流光散景",
    "orbit-block-sweep-60": "轨道环绕扫光",
    "mirror-block-wisp-16s": "游丝环绕扫光",
    "wisp-block-tail-60": "拖尾游丝光尾",
    "combined-grand": "三效合并",
    "ab-sequential-chain": "AB块状光粒",
    "head-wave-motion": "人物微动加强",
    "mist-dawn-03": "晨光金瓣花瓣",
    "wisp-arc-ribbon-60": "游丝弧带层次扫光",
}


class V079PreviewNameStyleTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.window = MainWindow({**DEFAULT_SETTINGS, "language": "zh"})
        self.window._migration_timer.stop()
        timer = getattr(self.window, "_font_coverage_timer", None)
        if timer is not None:
            timer.stop()
        self.addCleanup(self.window.close)
        self.addCleanup(self._reset_language)

    def _reset_language(self):
        i18n.set_language("zh")

    def test_category_display_names_follow_simplified_preview_folders(self):
        for full_name, short_name in EXPECTED_CATEGORY_SHORT_ZH.items():
            self.assertEqual(i18n.tr_category_short(full_name), short_name)
            self.assertEqual(i18n.tr_category_title(full_name), short_name)
            # 稳定分类键和完整名称继续保留给搜索、tooltip、历史记录和逻辑路由。
            self.assertEqual(i18n.tr_category(full_name), full_name)

        for button, category in self.window.home.category_buttons:
            self.assertEqual(button.text(), EXPECTED_CATEGORY_SHORT_ZH[category])
            self.assertEqual(button.toolTip(), category)

        self.window.open_category("多效串联综合融合")
        page = self.window.category_page
        self.assertEqual(page.title.text(), "多效串联融合")
        self.assertEqual(page.title.toolTip(), "多效串联综合融合")

    def test_all_effect_chips_use_user_style_short_names_without_embedded_duration(self):
        self.assertEqual(len(EFFECTS), 25)
        self.assertEqual(len(EXPECTED_EFFECT_SHORT_ZH), len(EFFECTS))

        for effect in EFFECTS:
            expected = EXPECTED_EFFECT_SHORT_ZH[effect["id"]]
            actual = i18n.tr_effect_short_name(effect["id"], effect["name"])
            self.assertEqual(actual, expected, effect["id"])
            self.assertNotIn("版", actual)
            self.assertNotIn("八秒", actual)
            self.assertNotIn("六秒", actual)
            self.assertNotIn("十六秒", actual)
            self.assertNotRegex(actual, r"\d+s$")

        for category in CATEGORIES:
            self.window.open_category(category)
            page = self.window.category_page
            self.assertEqual(page.effect_list.count(), len([
                effect for effect in EFFECTS if effect["category"] == category
            ]))
            for row in range(page.effect_list.count()):
                item = page.effect_list.item(row)
                effect_id = item.data(Qt.UserRole)
                effect = next(effect for effect in EFFECTS if effect["id"] == effect_id)
                expected = EXPECTED_EFFECT_SHORT_ZH[effect_id]
                duration = format_effect_duration_short(effect)
                widget = page.effect_list.itemWidget(item)

                self.assertEqual(widget.label.text(), expected)
                self.assertEqual(widget.duration_label.text(), duration)
                self.assertEqual(item.text(), f"{expected} {duration}")
                self.assertIn(expected, item.toolTip())
                self.assertIn(duration, item.toolTip())

    def test_english_labels_remain_translated_and_single_line_for_title(self):
        i18n.set_language("en")
        for effect in EFFECTS:
            label = i18n.tr_effect_short_name(effect["id"], effect["name"])
            self.assertTrue(label.strip())
            self.assertFalse(any("\u4e00" <= char <= "\u9fff" for char in label), label)

        for full_name in CATEGORIES:
            title = i18n.tr_category_title(full_name)
            self.assertNotIn("\n", title)
            self.assertFalse(any("\u4e00" <= char <= "\u9fff" for char in title), title)

    def test_queue_status_uses_compact_effect_name(self):
        item = {
            "status": "等待中",
            "effect": {
                "id": "breeze-glitch-fluid-8s",
                "name": "微风故障流体-八秒慢版",
            },
            "stage": "等待制作",
            "busy": False,
            "percent": 0,
        }
        text = self.window._queue_status_text(item)
        self.assertIn("微风故障", text)
        self.assertNotIn("微风故障流体", text)


if __name__ == "__main__":
    unittest.main()
