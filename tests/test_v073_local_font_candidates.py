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

from PySide6.QtWidgets import QApplication

from wallpaper_studio import i18n
from wallpaper_studio.app import (
    MainWindow,
    application_font_families,
    build_application_stylesheet,
    configure_application_font,
    ensure_font_loaded,
    font_fallback_families,
    font_profile_available,
    font_supports_ui_text,
    get_font_profile,
    load_system_font,
    normalize_font_choice,
    resolve_font_family,
    system_font_path,
    visible_font_profiles,
)

app = QApplication.instance() or QApplication([])

NEW_FONT_IDS = (
    "yan_kai_traditional",
    "greatwall_caiyun_tc",
)
REMOVED_FONT_IDS = ("tielan", "zcool_kuaile")


class V073LocalFontCandidateTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")

    def tearDown(self):
        i18n.set_language("zh")
        configure_application_font(app, {"font_family": "auto"})

    def test_new_candidates_are_added_without_removing_existing_fonts(self):
        profile_ids = [profile["id"] for profile in visible_font_profiles()]

        for font_id in ("auto", "douyin", "alibaba", "sourcehan"):
            self.assertIn(font_id, profile_ids)
        self.assertNotIn("yahei", profile_ids)

        for font_id in NEW_FONT_IDS:
            profile = get_font_profile(font_id)
            self.assertEqual(profile["id"], font_id)
            self.assertTrue(profile["family"])
            self.assertTrue(profile["label_zh"])
            self.assertTrue(profile["label_en"])
            self.assertTrue(profile["file_names"])
            self.assertTrue(profile.get("load_from_file"))

        for font_id in REMOVED_FONT_IDS:
            self.assertNotIn(font_id, profile_ids)
            self.assertEqual(normalize_font_choice(font_id), "auto")

    def test_new_candidate_labels_have_english_translations(self):
        i18n.set_language("en")
        try:
            for font_id in NEW_FONT_IDS:
                profile = get_font_profile(font_id)
                translated = i18n.tr(profile["label_zh"])
                self.assertTrue(translated)
                self.assertNotEqual(translated, profile["label_zh"])
                self.assertFalse(any("\u4e00" <= char <= "\u9fff" for char in translated))
        finally:
            i18n.set_language("zh")

    def test_available_local_font_files_load_and_resolve(self):
        if sys.platform != "win32":
            self.skipTest("Local Windows font files are only probed on Windows")

        for font_id in NEW_FONT_IDS:
            profile = get_font_profile(font_id)
            if not font_profile_available(profile):
                self.skipTest(f"{font_id} is not installed in this environment")

            font_path = system_font_path(profile)
            self.assertIsNotNone(font_path)
            assert font_path is not None
            self.assertTrue(font_path.is_file())

            families = load_system_font(profile)
            self.assertTrue(families)
            self.assertTrue(all(family for family in families))
            self.assertEqual(load_system_font(profile), families)

            family = resolve_font_family(font_id)
            self.assertTrue(family)
            self.assertEqual(family, families[0])
            ensure_font_loaded(font_id, family)
            self.assertEqual(normalize_font_choice(font_id), font_id)

    def test_decorative_system_fonts_keep_readable_fallback_stack(self):
        for font_id in NEW_FONT_IDS:
            profile = get_font_profile(font_id)
            if not font_profile_available(profile):
                self.skipTest(f"{font_id} is not installed in this environment")

            family = resolve_font_family(font_id)
            families = application_font_families(font_id, family)
            self.assertEqual(families[0], family)
            self.assertIn("Microsoft YaHei UI", families)

            stylesheet = build_application_stylesheet(
                family, font_fallback_families(profile)
            )
            self.assertNotIn("font-family:", stylesheet)

        if font_profile_available(get_font_profile("greatwall_caiyun_tc")):
            font = configure_application_font(
                app, {"font_family": "greatwall_caiyun_tc"}
            )
            self.assertEqual(font.families()[0], "长城彩云体繁")
            self.assertIn("Microsoft YaHei UI", font.families())
            self.assertNotIn("font-family:", app.styleSheet())

    def test_incomplete_decorative_font_is_disabled_and_falls_back(self):
        def supports_only_others(profile, *, probe=True):
            return profile["id"] != "greatwall_caiyun_tc"

        with patch(
            "wallpaper_studio.app.font_profile_available",
            return_value=True,
        ), patch(
            "wallpaper_studio.app.font_supports_ui_text",
            side_effect=supports_only_others,
        ) as support_check:
            settings = {"font_family": "greatwall_caiyun_tc"}
            font = configure_application_font(app, settings)
            self.assertEqual(settings["font_family"], "auto")
            self.assertEqual(font.families()[0], "Microsoft YaHei UI")

            window = MainWindow(settings)
            window._migration_timer.stop()
            font_timer = getattr(window, "_font_coverage_timer", None)
            if font_timer is not None:
                font_timer.stop()
            self.addCleanup(window.close)
            support_check.reset_mock()
            window._populate_font_selector()
            self.assertTrue(
                all(call.kwargs.get("probe") is False for call in support_check.call_args_list)
            )

            support_check.reset_mock()
            window._audit_font_coverage()
            self.assertTrue(
                any(call.kwargs.get("probe") is True for call in support_check.call_args_list)
            )
            index = window.font_combo.findData("greatwall_caiyun_tc")
            self.assertGreaterEqual(index, 0)
            item = window.font_combo.model().item(index)
            self.assertIsNotNone(item)
            self.assertFalse(item.isEnabled())
            self.assertIn("缺常用字", window.font_combo.itemText(index))
            self.assertTrue(item.toolTip())

    def test_missing_local_font_is_hidden_and_falls_back_to_default(self):
        with patch("wallpaper_studio.app.system_font_path", return_value=None):
            for font_id in NEW_FONT_IDS:
                profile = get_font_profile(font_id)
                self.assertFalse(font_profile_available(profile))
                self.assertNotIn(
                    font_id,
                    [item["id"] for item in visible_font_profiles()],
                )
                self.assertEqual(normalize_font_choice(font_id), "auto")

    def test_font_selector_exposes_available_new_candidates_in_both_languages(self):
        window = MainWindow()
        window._migration_timer.stop()
        self.addCleanup(window.close)
        self.addCleanup(
            configure_application_font, app, {"font_family": "auto"}
        )
        app.processEvents()

        available_ids = {
            profile["id"] for profile in visible_font_profiles()
        }
        try:
            for font_id in NEW_FONT_IDS:
                if font_id in available_ids:
                    self.assertGreaterEqual(window.font_combo.findData(font_id), 0)

            i18n.set_language("en")
            window._populate_font_selector()
            app.processEvents()

            for font_id in NEW_FONT_IDS:
                index = window.font_combo.findData(font_id)
                if index >= 0:
                    text = window.font_combo.itemText(index)
                    self.assertTrue(text)
                    self.assertFalse(
                        any("\u4e00" <= char <= "\u9fff" for char in text),
                        text,
                    )
        finally:
            i18n.set_language("zh")
            window._populate_font_selector()


if __name__ == "__main__":
    unittest.main(verbosity=2)
