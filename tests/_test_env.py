# -*- coding: utf-8 -*-
"""测试进程的统一环境：安装界面翻译层，并固定中文设置，避免本机设置影响断言。"""

from pathlib import Path
from unittest.mock import patch

from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication

from wallpaper_studio import app as app_module
from wallpaper_studio import i18n
from wallpaper_studio.store import DEFAULT_SETTINGS

# offscreen 最小字体库通常不枚举 Windows 系统字体；在 QApplication 创建后预载内置
# 字体，让布局测试的 QFontMetrics 有真实字形度量，避免把缺失字体的全角回退宽度
# 误判成界面溢出。这里只挂钩构造，不能在导入阶段直接创建第二个 QApplication。
_bundled_font = Path(__file__).resolve().parents[1] / "assets" / "fonts" / "DouyinSans" / "DouyinSansBold.ttf"
if _bundled_font.exists():
    _original_qapplication_init = QApplication.__init__

    def _qapplication_init_with_test_fonts(self, *args, **kwargs):
        _original_qapplication_init(self, *args, **kwargs)
        if not getattr(self, "_wm_test_fonts_loaded", False):
            QFontDatabase().addApplicationFont(str(_bundled_font))
            self._wm_test_fonts_loaded = True

    QApplication.__init__ = _qapplication_init_with_test_fonts

i18n.install_i18n()
patch.object(
    app_module,
    "load_settings",
    side_effect=lambda: {**DEFAULT_SETTINGS, "language": "zh"},
).start()
# 界面测试不写本机真实设置；需要断言保存行为的用例会再次 patch 覆盖。
patch.object(app_module, "save_settings").start()
# 测试只验证界面与任务链路，不扫描/整理本机真实成品目录。
patch.object(
    app_module,
    "migrate_legacy_output_folder",
    return_value={"moved": []},
).start()
