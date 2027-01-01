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


class V084SecondaryMenuFontTests(unittest.TestCase):
    def test_dropdown_menus_are_three_px_smaller_after_global_scale(self):
        scaled_qss = scale_qss_font_sizes(STYLE_QSS)

        # v084 首次把二级菜单从运行时 18px 下调；v085 继续收紧字号和内边距。
        # 顶部菜单栏保持 v081 的 16px，二级菜单必须始终小于常驻菜单栏。
        self.assertLess(rule_font_size(scaled_qss, "QMenu"), rule_font_size(scaled_qss, "QMenuBar"))
        self.assertEqual(rule_font_size(scaled_qss, "QMenuBar"), 16)
        self.assertEqual(rule_font_size(scaled_qss, "QMenuBar::item"), 16)


if __name__ == "__main__":
    unittest.main()
