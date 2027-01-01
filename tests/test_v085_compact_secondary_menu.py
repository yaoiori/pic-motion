# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import re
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

from wallpaper_studio.app import STYLE_QSS, scale_qss_font_sizes

app = QApplication.instance() or QApplication([])


def rule_font_size(qss: str, selector: str) -> int:
    pattern = re.compile(
        rf"{re.escape(selector)}\s*\{{[^}}]*?font-size:\s*(\d+)px",
        re.IGNORECASE | re.DOTALL,
    )
    match = pattern.search(qss)
    assert match is not None, f"missing font-size rule for {selector}"
    return int(match.group(1))


def rule_property(qss: str, selector: str, property_name: str) -> str:
    pattern = re.compile(
        rf"{re.escape(selector)}\s*\{{[^}}]*?{re.escape(property_name)}\s*:\s*([^;}}]+);",
        re.IGNORECASE | re.DOTALL,
    )
    match = pattern.search(qss)
    assert match is not None, f"missing {property_name} rule for {selector}"
    return " ".join(match.group(1).split())


class V085CompactSecondaryMenuTests(unittest.TestCase):
    def test_secondary_menu_is_smaller_and_tighter_than_v084(self):
        scaled_qss = scale_qss_font_sizes(STYLE_QSS)

        # 运行时字号：基础 10px + 全局 3px = 13px；顶部菜单栏仍为 16px。
        self.assertEqual(rule_font_size(scaled_qss, "QMenu"), 13)
        self.assertEqual(rule_font_size(scaled_qss, "QMenuBar"), 16)
        self.assertEqual(rule_font_size(scaled_qss, "QMenuBar::item"), 16)

        # 菜单外框和菜单项上下间隙大幅收紧，避免每行像大按钮。
        self.assertEqual(rule_property(scaled_qss, "QMenu", "padding"), "3px")
        self.assertEqual(rule_property(scaled_qss, "QMenu::item", "padding"), "4px 14px")
        self.assertEqual(rule_property(scaled_qss, "QMenu::separator", "margin"), "3px 8px")


if __name__ == "__main__":
    unittest.main()
