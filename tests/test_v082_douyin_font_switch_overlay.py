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

try:
    from tests import _test_env  # noqa: F401
except ImportError:
    import _test_env  # noqa: F401

from PySide6.QtWidgets import QApplication

from wallpaper_studio import i18n
import wallpaper_studio.app as app_module
from wallpaper_studio.app import MainWindow, StartupOverlay, configure_application_font
from wallpaper_studio.store import DEFAULT_SETTINGS

app = QApplication.instance() or QApplication([])


class V082DouyinFontSwitchOverlayTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.window = MainWindow({**DEFAULT_SETTINGS, "language": "zh"})
        self.window._migration_timer.stop()
        font_timer = getattr(self.window, "_font_coverage_timer", None)
        if font_timer is not None:
            font_timer.stop()
        self.addCleanup(self.window.close)
        self.addCleanup(self._reset_language_and_font)

    def _reset_language_and_font(self):
        i18n.set_language("zh")
        configure_application_font(app, {"font_family": "auto"})

    def _apply_with_fast_helpers(self, font_id: str):
        with (
            patch.object(app_module, "save_settings"),
            patch.object(app_module, "font_supports_ui_text", return_value=True),
            patch.object(app_module, "resolve_font_family", return_value="Test Font"),
            patch.object(app_module, "ensure_font_loaded", return_value=None),
            patch.object(app_module, "application_font_families", return_value=["Test Font"]),
            patch.object(app_module, "propagate_application_font") as propagate,
            patch.object(MainWindow, "_refresh_layout_after_language"),
            patch.object(StartupOverlay, "show_for") as show_for,
        ):
            applied = self.window._apply_font_choice(font_id)
        return applied, propagate, show_for

    def test_douyin_uses_fast_nomerge_path_without_overlay(self):
        applied, propagate, show_for = self._apply_with_fast_helpers("douyin")

        self.assertTrue(applied)
        propagate.assert_called_once()
        show_for.assert_not_called()
        kwargs = propagate.call_args.kwargs
        self.assertEqual(kwargs["style_strategy"], app_module.DOUYIN_FAST_STYLE)
        self.assertEqual(kwargs["safe_families"], app_module.SYSTEM_SAFE_FONT_FAMILIES)
        self.assertIsNone(self.window._font_loading_overlay)

    def test_local_decorative_font_keeps_overlay_path(self):
        applied, propagate, show_for = self._apply_with_fast_helpers("greatwall_caiyun_tc")

        self.assertTrue(applied)
        propagate.assert_called_once()
        show_for.assert_called_once()
        args, kwargs = show_for.call_args
        self.assertIs(args[0], self.window)
        self.assertEqual(kwargs.get("title"), "正在切换字体")
        self.assertIn("正在应用字体", args[1])
        self.assertIsNotNone(self.window._font_loading_overlay)
        self.assertEqual(
            propagate.call_args.kwargs["style_strategy"],
            app_module.DEFAULT_FONT_STYLE,
        )
        self.assertIsNone(propagate.call_args.kwargs["safe_families"])

    def test_normal_system_fonts_keep_existing_no_overlay_path(self):
        for font_id in ("auto", "alibaba", "sourcehan"):
            with self.subTest(font_id=font_id):
                applied, propagate, show_for = self._apply_with_fast_helpers(font_id)

                self.assertTrue(applied)
                propagate.assert_called_once()
                show_for.assert_not_called()
                self.assertIsNone(self.window._font_loading_overlay)


if __name__ == "__main__":
    unittest.main()
