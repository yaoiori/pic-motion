# -*- coding: utf-8 -*-
from __future__ import annotations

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

from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication

from wallpaper_studio import i18n
from wallpaper_studio.app import MainWindow
from wallpaper_studio.catalog import AUTHOR, VERSION

app = QApplication.instance() or QApplication([])


class V0311SupportCardTests(unittest.TestCase):
    def setUp(self):
        i18n.set_language("zh")
        self.window = MainWindow()
        self.window._migration_timer.stop()
        self.window.resize(1280, 860)
        self.window.show()
        app.processEvents()

    def tearDown(self):
        self.window.queue.items.clear()
        self.window.close()
        app.processEvents()
        i18n.set_language("zh")

    def test_version_is_at_least_v0311(self):
        version_tuple = tuple(int(part) for part in VERSION.split("."))
        self.assertGreaterEqual(version_tuple, (0, 3, 11))

    def test_support_card_is_in_upper_right_with_meme_slot(self):
        home = self.window.home
        card = home.support_card
        self.assertEqual(card.objectName(), "SupportCard")
        self.assertEqual(home.meme_slot.objectName(), "MemeSlot")
        self.assertEqual(home.meme_slot.text(), "表情包位")
        self.assertEqual(home.meme_slot.width(), 82)
        self.assertEqual(home.meme_slot.height(), 82)
        self.assertTrue(home.support_btn.text())

        content = home.scroll.widget()
        self.assertGreater(card.x(), content.width() - 430)
        self.assertLess(card.y(), 140)

    def test_support_controls_open_author_github(self):
        with patch("wallpaper_studio.app.open_url") as open_url_mock:
            self.window.home.support_btn.click()
            self.window.home.meme_slot.clicked.emit()

        self.assertEqual(open_url_mock.call_count, 2)
        open_url_mock.assert_called_with(AUTHOR)

    def test_support_card_translates_to_english(self):
        with patch("wallpaper_studio.app.save_settings"):
            self.window._toggle_language()
            app.processEvents()
            self.window._refresh_layout_after_language()
            app.processEvents()

        self.assertEqual(i18n.language(), "en")
        self.assertEqual(self.window.home.support_btn.text(), "Open GitHub")
        self.assertEqual(self.window.home.meme_slot.text(), "Meme slot")

    def test_meme_image_is_loaded_from_support_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            support_dir = Path(tmp) / "assets" / "support"
            support_dir.mkdir(parents=True)
            image_path = support_dir / "meme.png"
            pixmap = QPixmap(20, 20)
            pixmap.fill()
            self.assertTrue(pixmap.save(str(image_path)))

            with patch("wallpaper_studio.app.app_root", return_value=Path(tmp)):
                self.window.home._load_support_meme()

            self.assertFalse(self.window.home.meme_slot.pixmap().isNull())
            self.assertEqual(self.window.home.meme_slot.text(), "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
