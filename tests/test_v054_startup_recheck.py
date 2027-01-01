# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:  # 兼容 python -m unittest discover -s tests 与 tests. 包路径两种方式
    from tests import _test_env  # noqa: F401
except ImportError:
    import _test_env  # noqa: F401

from wallpaper_studio import app as app_module
from wallpaper_studio.app import (
    MainWindow,
    configure_application_font,
    ensure_font_loaded,
)

app = QApplication.instance() or QApplication([])


class StartupSettingsReuseTests(unittest.TestCase):
    def test_main_window_reuses_provided_settings_without_reloading(self):
        settings = {
            "output_dir": str(ROOT),
            "resolution": "720p",
            "autoplay_preview": True,
            "keep_temp_on_success": False,
            "language": "zh",
            "font_family": "yahei",
        }
        with patch.object(app_module, "load_settings") as load_settings:
            window = MainWindow(settings)
            try:
                load_settings.assert_not_called()
                self.assertEqual(window.settings["resolution"], "720p")
                self.assertEqual(window.home.selected_resolution(), "720p")
            finally:
                window._migration_timer.stop()
                window.close()
                app.processEvents()

    def test_app_main_passes_loaded_settings_to_main_window(self):
        settings = {"language": "zh", "font_family": "yahei"}
        fake_app = MagicMock()
        fake_window = MagicMock()
        fake_app.exec.return_value = 0

        with patch.object(app_module, "QApplication", return_value=fake_app), \
             patch.object(app_module, "MainWindow", return_value=fake_window) as main_window, \
             patch.object(app_module, "configure_application_font"), \
             patch.object(app_module, "install_crash_logging"), \
             patch.object(app_module, "bring_window_to_front"), \
             patch.object(app_module, "load_settings", return_value=settings), \
             patch.object(app_module.i18n, "install_i18n"), \
             patch.object(app_module.i18n, "set_language"):
            result = app_module.main(None)

        self.assertEqual(result, 0)
        main_window.assert_called_once_with(settings)
        fake_window.show.assert_called_once_with()


class StartupFontResolutionTests(unittest.TestCase):
    def test_configure_font_resolves_auto_family_once(self):
        old_font = app.font()
        old_qss = app.styleSheet()
        try:
            with patch.object(
                app_module, "select_preferred_font_family", return_value="DouyinSans"
            ) as select_family, patch.object(
                app_module, "ensure_bundled_family_loaded"
            ) as ensure_bundled:
                font = configure_application_font(
                    app, {"font_family": "auto"}
                )

            select_family.assert_called_once_with()
            ensure_bundled.assert_called_once_with("DouyinSans")
            self.assertEqual(font.family(), "DouyinSans")
        finally:
            app.setFont(old_font)
            app.setStyleSheet(old_qss)

    def test_ensure_font_loaded_reuses_provided_family(self):
        with patch.object(app_module, "resolve_font_family") as resolve_family, \
             patch.object(app_module, "ensure_bundled_family_loaded") as ensure_bundled:
            ensure_font_loaded("auto", "DouyinSans")

        resolve_family.assert_not_called()
        ensure_bundled.assert_called_once_with("DouyinSans")


class StartupImportLazyTests(unittest.TestCase):
    def test_update_checker_module_is_not_imported_at_app_import(self):
        env = os.environ.copy()
        env["QT_QPA_PLATFORM"] = "offscreen"
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import wallpaper_studio.app; import sys; "
                "assert 'wallpaper_studio.updater' not in sys.modules; print('ok')",
            ],
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        self.assertIn("ok", result.stdout)


if __name__ == "__main__":
    unittest.main()
