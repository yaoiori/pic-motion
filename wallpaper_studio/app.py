# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import os
import random
import re
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QEventLoop, QObject, QRect, QRectF, QSize, Qt, QUrl, QTimer, Signal
from PySide6.QtGui import (
    QAction, QBrush, QColor, QDesktopServices, QDragEnterEvent, QDropEvent, QFont,
    QFontDatabase, QFontInfo, QFontMetrics, QIcon, QImage, QImageReader, QKeySequence,
    QLinearGradient, QMovie, QPainter, QPainterPath, QPalette, QPen, QPixmap, QRawFont,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QComboBox, QDialog, QFileDialog, QFrame, QGridLayout,
    QHBoxLayout, QLabel, QLineEdit, QListView, QListWidget, QListWidgetItem, QMainWindow,
    QMenu, QMenuBar, QPushButton, QRadioButton, QScrollArea, QSizePolicy, QSplitter,

    QStackedWidget, QStatusBar, QStyledItemDelegate, QTableWidget, QTableWidgetItem,
    QTextEdit, QToolTip, QVBoxLayout, QWidget, QHeaderView, QProgressBar,
)

from .app_paths import app_data_dir, jobs_dir, logs_dir
from .catalog import (
    AUTHOR, AUTHOR_HOME_URL, AUTHOR_TOOLS_URL, CATEGORIES, EFFECTS,
    EFFECTS_BY_ID, EMAIL, RELEASES_URL, RESOLUTIONS, VERSION,
    categories_with_effects, resolution_label,
)
from .diagnostics import export_diagnostic_bundle, install_crash_logging
from .image_fit import (
    CANVAS_RATIO_16_9,
    CANVAS_RATIO_4_3,
    FIT_COVER,
    count_canvas_ratios,
    format_aspect_details,
    is_close_to_four_three,
    is_safe_landscape_aspect,
)
from . import i18n
from .media_tools import app_root
from .native_splash import bring_window_to_front
from .store import (
    LEGACY_OUTPUT_DIR,
    default_output_dir,
    load_history,
    load_settings,
    save_settings,
)
from .tasks import (
    TaskQueue,
    estimate_task_seconds,
    friendly_error,
    migrate_legacy_output_folder,
)
from .windowless import install_windowless_subprocess

install_windowless_subprocess()

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".avif"}
LOW_RESOLUTION_LIMIT = 512
BUNDLED_FONT_DIR = app_root() / "assets" / "fonts"
APP_ICON_PATH = app_root() / "assets" / "app-icon.ico"
WINDOWS_APP_USER_MODEL_ID = "PicMotion.WallpaperMotionStudio"


def read_image_dimensions(image_path: str | Path) -> tuple[int, int] | None:
    """读取用户看到的尺寸，并正确处理手机照片的 EXIF 旋转方向。"""
    path = str(image_path)

    # QImageReader.size() 只返回文件存储尺寸，不会按 EXIF orientation 交换宽高；
    # 手机竖拍照常以横像素存储并带旋转标记，因此优先用 PIL 读取方向标记。
    try:
        from PIL import Image

        with Image.open(path) as image:
            width, height = image.size
            orientation = image.getexif().get(274, 1)
        if orientation in (5, 6, 7, 8):
            width, height = height, width
        if width > 0 and height > 0:
            return width, height
    except Exception:
        pass

    reader = QImageReader(path)
    if hasattr(reader, "setAutoTransform"):
        reader.setAutoTransform(True)

    # 先只读图片头；只有头部尺寸不可用时才解码整图，避免大图在 UI 线程兜底路径上卡顿。
    size = reader.size()
    if size.isValid() and size.width() > 0 and size.height() > 0:
        return size.width(), size.height()

    transformed = reader.read()
    if not transformed.isNull() and transformed.width() > 0 and transformed.height() > 0:
        return transformed.width(), transformed.height()

    pixmap = QPixmap(path)
    if not pixmap.isNull():
        return pixmap.width(), pixmap.height()
    return None


def find_low_resolution_images(
    image_paths: list[str] | tuple[str, ...],
    limit: int = LOW_RESOLUTION_LIMIT,
) -> list[tuple[str, int, int]]:
    """任一边低于阈值即视为低清；无法读取尺寸的图片交给后续制作流程处理。"""
    low_resolution: list[tuple[str, int, int]] = []
    for raw_path in image_paths:
        dimensions = read_image_dimensions(raw_path)
        if dimensions is None:
            continue
        width, height = dimensions
        if width < limit or height < limit:
            low_resolution.append((str(raw_path), width, height))
    return low_resolution


def format_low_resolution_details(
    low_resolution: list[tuple[str, int, int]],
    max_items: int = 8,
) -> str:
    lines = [
        f"{Path(path).name}  ·  {width}x{height}"
        for path, width, height in low_resolution[:max_items]
    ]
    remaining = len(low_resolution) - max_items
    if remaining > 0:
        lines.append(f"... +{remaining}")
    return "\n".join(lines)


def read_image_dimension_records(
    image_paths: list[str] | tuple[str, ...],
) -> list[tuple[str, int, int]]:
    """读取可识别图片尺寸，供比例建议、低清确认和入队前检查复用。"""
    records: list[tuple[str, int, int]] = []
    for raw_path in image_paths:
        dimensions = read_image_dimensions(raw_path)
        if dimensions is None:
            continue
        width, height = dimensions
        records.append((str(raw_path), width, height))
    return records


def find_aspect_mismatch_images(
    image_paths: list[str] | tuple[str, ...],
) -> list[tuple[str, int, int]]:
    """找出不适合 16:9 特效画布直接铺满的图片；损坏图片交给渲染链路。"""
    mismatch: list[tuple[str, int, int]] = []
    for raw_path, width, height in read_image_dimension_records(image_paths):
        if not is_safe_landscape_aspect(width, height):
            mismatch.append((raw_path, width, height))
    return mismatch


# 首页分类按钮使用的设计师常用马卡龙渐变：浅色渐变底 + 同色系深色文字。
# 顺序对应 catalog.CATEGORIES 中除“推荐特效”外的六个普通分类。
MACARON_PALETTE = [
    {
        "start": "#e8f7ff", "end": "#bfe6ff", "hover_start": "#d8f1ff", "hover_end": "#a8dcff",
        "border": "#8ed0f7", "hover_border": "#5bb8ec", "text": "#075985",
        "pressed_start": "#0ea5e9", "pressed_end": "#0369a1", "pressed_border": "#0369a1",
    },
    {
        "start": "#ffe8f2", "end": "#ffc6df", "hover_start": "#ffd9ea", "hover_end": "#ffb3d4",
        "border": "#f7a8c9", "hover_border": "#f472b6", "text": "#be185d",
        "pressed_start": "#ec4899", "pressed_end": "#be185d", "pressed_border": "#be185d",
    },
    {
        "start": "#ffefdd", "end": "#ffd2b0", "hover_start": "#ffe7cf", "hover_end": "#ffc49a",
        "border": "#f6c18b", "hover_border": "#f0a35e", "text": "#c2410c",
        "pressed_start": "#f6ad55", "pressed_end": "#c2410c", "pressed_border": "#c2410c",
    },
    {
        "start": "#e2fbf1", "end": "#b6f0d9", "hover_start": "#d3f8e9", "hover_end": "#9de9cc",
        "border": "#7fe3bd", "hover_border": "#34d399", "text": "#047857",
        "pressed_start": "#10b981", "pressed_end": "#047857", "pressed_border": "#047857",
    },
    {
        "start": "#fff8cc", "end": "#ffe79b", "hover_start": "#fff3b5", "hover_end": "#ffdc7a",
        "border": "#f4cf5b", "hover_border": "#f59e0b", "text": "#92610a",
        "pressed_start": "#f59e0b", "pressed_end": "#b45309", "pressed_border": "#b45309",
    },
    {
        "start": "#e2f9fc", "end": "#b8edf5", "hover_start": "#d2f5fa", "hover_end": "#9fe4ef",
        "border": "#74d8e7", "hover_border": "#22d3ee", "text": "#0e7490",
        "pressed_start": "#06b6d4", "pressed_end": "#0e7490", "pressed_border": "#0e7490",
    },
]

# 推荐分类在首页使用橙红渐变；普通分类沿用首页对应马卡龙色，
# 让分类页效果芯片与首页分类入口保持同一套视觉语言。
RECOMMENDED_EFFECT_PALETTE = {
    "start": "#fff1e8", "end": "#ffd3c2",
    "hover_start": "#ffe7d9", "hover_end": "#ffc2aa",
    "border": "#fb923c", "hover_border": "#f97316", "text": "#9a3412",
    "pressed_start": "#fb923c", "pressed_end": "#dc2626",
    "pressed_border": "#c2410c",
}

# 兼容旧测试和独立控件默认值；生产分类页按 category 取首页同色板。
EFFECT_ROW_PALETTE = {
    **MACARON_PALETTE[0],
    "bg": "#f0fbff",
    "hover": "#e0f2fe",
}


def effect_palette_for_category(category: str) -> dict:
    if category == "推荐特效":
        return RECOMMENDED_EFFECT_PALETTE
    try:
        palette_index = CATEGORIES.index(category)
    except ValueError:
        palette_index = 0
    return MACARON_PALETTE[palette_index % len(MACARON_PALETTE)]

APP_FONT_FAMILIES = [
    "Microsoft YaHei UI", "Alibaba PuHuiTi 3.0", "Source Han Sans SC",
    "PingFang SC", "Segoe UI",
]
# NoFontMerging 下不要传多字体族：本机 Qt 6.8.3 实测多族 + NoFontMerging 会访问冲突。
# 安全控件只指定一个覆盖常用简繁中文的系统族。
SYSTEM_SAFE_FONT_FAMILIES = ["Microsoft YaHei UI"]

DOUYIN_FONT_ID = "douyin"
# 抖音美好体只覆盖常用简体字。NoFontMerging 可避开 Qt/DirectWrite 首次遇到缺字时
# 遍历系统字体做 fallback 的一次性长阻塞；固定繁体控件、Emoji 和动态路径/表格数据
# 则单独使用雅黑回退字体，避免缺字空白。
DOUYIN_FAST_STYLE = QFont.StyleStrategy.NoFontMerging
DEFAULT_FONT_STYLE = QFont.StyleStrategy.PreferDefault
SYSTEM_FONT_SAFE_OBJECT_NAMES = {
    "FontSelector",
    "TraditionalButton",
    "StarText",
    "OutputPathEdit",
    "InlineDecisionText",
    "QueueErrorPanel",
}

# 字体切换器展示默认字体、抖音/阿里/思源候选，以及本机已安装的特色中文字体；
# “微软雅黑 UI”合并进默认字体，不再作为重复项显示。抖音美好体当前只有 Bold 字重，
# 若真实界面显得过粗可下移。
FONT_PROFILES = (
    {
        "id": "auto",
        "family": None,
        "label_zh": "默认字体",
        "label_en": "Default font",
        "file_names": (),
    },
    {
        "id": "yahei",
        "family": "Microsoft YaHei UI",
        "label_zh": "微软雅黑 UI",
        "label_en": "Microsoft YaHei UI",
        "file_names": ("msyh.ttc", "msyh.ttf"),
    },
    {
        "id": "douyin",
        "family": "DouyinSans",
        "label_zh": "抖音美好体",
        "label_en": "Douyin Sans",
        "file_names": ("DouyinSansBold.ttf", "DouyinSans.ttf"),
        "bundled_files": ("DouyinSans/DouyinSansBold.ttf",),
    },
    {
        "id": "alibaba",
        "family": "Alibaba PuHuiTi 3.0",
        "label_zh": "阿里巴巴普惠体 3.0",
        "label_en": "Alibaba PuHuiTi 3.0",
        "file_names": ("Alibaba-PuHuiTi-Medium.ttf", "Alibaba-PuHuiTi-Regular.ttf"),
    },
    {
        "id": "sourcehan",
        "family": "Source Han Sans SC",
        "label_zh": "思源黑体 SC",
        "label_en": "Source Han Sans SC",
        "file_names": ("SourceHanSansSC-Regular.otf", "SourceHanSansSC-Normal.otf"),
    },
    {
        "id": "yan_kai_traditional",
        # 本机字体内部族名仍为混合字形；展示名按用户要求使用繁体，不能贸然改 family。
        "family": "颜體楷書繁體",
        "label_zh": "顏體楷書繁體",
        "label_en": "Yan Kai TC",
        "file_names": ("書體坊顏體㊣.TTF", "书体坊颜体.ttf"),
        "load_from_file": True,
        "hidden_from_selector": True,
    },
    {
        "id": "greatwall_caiyun_tc",
        "family": "长城彩云体繁",
        "label_zh": "長城彩雲體繁",
        "label_en": "Great Wall CaiYun TC",
        "file_names": ("长城彩云体繁.TTF",),
        "load_from_file": True,
    },
)

# Windows 下不要一次性把多族列表交给 QFont.setFamilies()：Qt 6.10 以后会在字体
# 数据库填充阶段读取大量本地化别名；缺失 family 和长回退链还会在首个文字控件布局时
# 触发昂贵匹配。这里只用文件存在性做一次轻量探测，选中一个已安装的主字体；缺字仍由
# Qt 的字体合并/系统回退处理。
WINDOWS_FONT_CANDIDATES = tuple(
    (profile["family"], profile["file_names"])
    for profile in FONT_PROFILES
    if profile["family"] and profile["file_names"]
)


def windows_font_directories() -> list[Path]:
    directories: list[Path] = []
    windows_dir = os.environ.get("WINDIR") or r"C:\Windows"
    directories.append(Path(windows_dir) / "Fonts")
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        directories.append(Path(local_app_data) / "Microsoft" / "Windows" / "Fonts")

    unique: list[Path] = []
    seen: set[str] = set()
    for directory in directories:
        key = str(directory).lower()
        if key not in seen:
            seen.add(key)
            unique.append(directory)
    return unique


def bundled_font_path(profile: dict) -> Path | None:
    for relative_name in profile.get("bundled_files", ()):
        font_path = BUNDLED_FONT_DIR / relative_name
        if font_path.is_file():
            return font_path
    return None


def system_font_path(profile: dict) -> Path | None:
    if sys.platform != "win32":
        return None
    for directory in windows_font_directories():
        for file_name in profile.get("file_names", ()):
            font_path = directory / file_name
            if font_path.is_file():
                return font_path
    return None


def font_profile_available(profile: dict) -> bool:
    if profile.get("id") == "auto":
        return True
    if bundled_font_path(profile) is not None:
        return True
    if sys.platform != "win32":
        # 非 Windows 测试/开发环境不扫描系统字体目录，交给 Qt 自身字体匹配。
        return True
    return system_font_path(profile) is not None


# 只在用户选中本机装饰字体时做一次轻量字形覆盖检查；不进入启动路径。
# 某些字体文件虽然注册了大量编码，但常用字对应空白字形，Qt 不会自动回退，
# 直接全局应用会导致界面缺字。
UI_FONT_ESSENTIAL_CHARS = (
    "字体体帮字效图片动效选择效果队列制作分辨率比例输出目录浏览开始取消保存删除"
    "打开文件夹确认错误提示成功失败请检查视频渲染预览批量任务进度完成剩余时间预计"
    "设置语言切换默认抖音阿里思源颜长城彩云繁简长宽高画质音频字幕编码格式"
    "路径名称大小状态操作返回首页继续等待加载调整尺寸启动编码"
)
UI_FONT_MIN_COVERAGE = 0.95
_FONT_COVERAGE_CACHE_PATH = app_data_dir() / "font-coverage-cache.json"


def _load_font_coverage_cache() -> dict[str, bool]:
    try:
        data = json.loads(_FONT_COVERAGE_CACHE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(key): bool(value) for key, value in data.items() if isinstance(value, bool)}


def _save_font_coverage_cache() -> None:
    try:
        _FONT_COVERAGE_CACHE_PATH.write_text(
            json.dumps(_UI_FONT_COVERAGE_CACHE, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )
    except OSError:
        # 缓存只用于加速；无写权限时不影响字体选择和制作。
        pass


_UI_FONT_COVERAGE_CACHE: dict[str, bool] = _load_font_coverage_cache()


def _font_coverage_cache_key(profile: dict) -> str | None:
    if sys.platform != "win32" or not profile.get("load_from_file"):
        return None
    font_path = system_font_path(profile)
    if font_path is None:
        return None
    try:
        stat = font_path.stat()
    except OSError:
        return None
    charset_key = "tw" if i18n.language() == "zh-TW" else "zh"
    return (
        f"{str(font_path.resolve()).lower()}|{stat.st_size}|"
        f"{stat.st_mtime_ns}|{charset_key}"
    )


def font_supports_ui_text(profile: dict, *, probe: bool = True) -> bool:
    if sys.platform != "win32" or not profile.get("load_from_file"):
        return True
    app = QApplication.instance()
    if app is None or app.platformName() != "windows":
        # offscreen 字体数据库不完整，不能据此判断用户真实 Windows 字体。
        return True

    cache_key = _font_coverage_cache_key(profile)
    if cache_key is None:
        return False
    if cache_key in _UI_FONT_COVERAGE_CACHE:
        return _UI_FONT_COVERAGE_CACHE[cache_key]
    if not probe:
        # 首窗先保证速度；未知字体在窗口显示后再异步探测并禁用坏字体。
        return True

    try:
        font_path = system_font_path(profile)
        if font_path is None:
            return False
        raw_font = QRawFont(str(font_path), 14)
        if not raw_font.isValid():
            result = False
        else:
            essential_text = UI_FONT_ESSENTIAL_CHARS
            if i18n.language() == "zh-TW" or profile.get("id") == "yan_kai_traditional":
                essential_text = i18n.to_traditional_chinese(essential_text)
            chars = set(essential_text)
            supported = sum(1 for char in chars if raw_font.supportsCharacter(ord(char)))
            result = supported / len(chars) >= UI_FONT_MIN_COVERAGE
        _UI_FONT_COVERAGE_CACHE[cache_key] = result
        _save_font_coverage_cache()
        return result
    except Exception:
        # 检查器异常时不要阻断用户选择；真实渲染仍由 Qt 字体回退处理。
        return True


def available_font_profiles() -> list[dict]:
    return [profile for profile in FONT_PROFILES if font_profile_available(profile)]


def visible_font_profiles() -> list[dict]:
    # “微软雅黑 UI”已合并进“默认字体”：auto 在 Windows 上解析到雅黑，
    # 下拉框不再同时出现两个重复项。颜体楷书繁体保留给繁体语言模式自动使用，
    # 但不作为可手动选择的下拉项展示。
    return [
        profile
        for profile in available_font_profiles()
        if profile["id"] != "yahei" and not profile.get("hidden_from_selector")
    ]


def normalize_font_choice(font_id: str | None) -> str:
    """把旧设置和不可用字体收敛到当前可见候选；yahei 合并到 auto。"""
    choice = str(font_id or "auto").strip() or "auto"
    if choice == "yahei":
        return "auto"
    profile = get_font_profile(choice)
    if profile.get("id") != choice or not font_profile_available(profile):
        return "auto"
    return choice


def get_font_profile(font_id: str | None) -> dict:
    wanted = str(font_id or "auto").strip()
    for profile in FONT_PROFILES:
        if profile["id"] == wanted:
            return profile
    return FONT_PROFILES[0]


_LOADED_BUNDLED_FONT_PATHS: set[str] = set()
_LOADED_SYSTEM_FONT_FAMILIES: dict[str, list[str]] = {}


def load_bundled_font(profile: dict) -> list[str]:
    font_path = bundled_font_path(profile)
    if font_path is None:
        return []

    cache_key = str(font_path.resolve()).lower()
    if cache_key in _LOADED_BUNDLED_FONT_PATHS:
        family = profile.get("family")
        return [family] if family else []

    font_id = QFontDatabase.addApplicationFont(str(font_path))
    if font_id < 0:
        return []

    families = list(QFontDatabase.applicationFontFamilies(font_id))
    if families:
        _LOADED_BUNDLED_FONT_PATHS.add(cache_key)
    return families


def load_system_font(profile: dict) -> list[str]:
    """按需加载本机字体文件，兼容已复制到 Fonts 目录但未完成系统注册的字体。"""
    font_path = system_font_path(profile)
    if font_path is None:
        return []

    cache_key = str(font_path.resolve()).lower()
    fallback_family = profile.get("family")
    if cache_key in _LOADED_SYSTEM_FONT_FAMILIES:
        return list(_LOADED_SYSTEM_FONT_FAMILIES[cache_key])

    font_id = QFontDatabase.addApplicationFont(str(font_path))
    if font_id < 0:
        families = [fallback_family] if fallback_family else []
    else:
        families = [
            family
            for family in QFontDatabase.applicationFontFamilies(font_id)
            if family and "?" not in family
        ]
        if not families and fallback_family:
            families = [fallback_family]

    if families:
        _LOADED_SYSTEM_FONT_FAMILIES[cache_key] = list(families)
    return list(families)


def ensure_bundled_family_loaded(family: str | None) -> None:
    if not family:
        return
    for profile in FONT_PROFILES:
        if profile.get("family") == family and profile.get("bundled_files"):
            load_bundled_font(profile)
            return


def ensure_font_loaded(font_id: str | None, family: str | None = None) -> None:
    profile = get_font_profile(font_id)
    if profile.get("bundled_files"):
        load_bundled_font(profile)
        return
    if profile.get("load_from_file"):
        load_system_font(profile)
        return

    # “自动推荐”可能解析到项目内置字体；调用方可先解析一次 family 并复用，
    # 避免启动阶段重复扫描字体文件。这里保留 None 时的兼容解析路径。
    target_family = family if family is not None else resolve_font_family(font_id)
    ensure_bundled_family_loaded(target_family)


def select_preferred_font_family() -> str | None:
    if sys.platform != "win32":
        return None

    # v058 起默认微软雅黑 UI；若精简系统缺少雅黑，再回退到内置抖音字体和其他候选。
    preferred_ids = ("yahei", "douyin", "alibaba", "sourcehan")
    for font_id in preferred_ids:
        profile = get_font_profile(font_id)
        family = profile.get("family")
        if family and font_profile_available(profile):
            return family

    for profile in available_font_profiles():
        family = profile.get("family")
        if family and profile["id"] != "auto":
            return family
    return None


def resolve_font_family(font_id: str | None = "auto") -> str | None:
    profile = get_font_profile(font_id)
    if not font_profile_available(profile):
        profile = FONT_PROFILES[0]

    if profile.get("load_from_file"):
        loaded_families = load_system_font(profile)
        if loaded_families:
            return loaded_families[0]

    family = profile.get("family")
    if family:
        return family
    return select_preferred_font_family()


def font_fallback_families(profile: dict) -> list[str]:
    # 本机装饰字体可能只覆盖常用字；选中后仍以雅黑等系统字体补齐缺字，避免界面出现空白。
    if profile.get("load_from_file"):
        return list(APP_FONT_FAMILIES)
    return [str(name) for name in profile.get("fallback_families", ()) if name]


def application_font_families(font_id: str | None, family: str | None = None) -> list[str]:
    profile = get_font_profile(font_id)
    primary = family if family is not None else resolve_font_family(font_id)
    families: list[str] = []
    if primary:
        families.append(primary)
    for fallback in font_fallback_families(profile):
        if fallback and fallback not in families:
            families.append(fallback)
    return families


def font_style_strategy_for_choice(font_id: str | None) -> QFont.StyleStrategy:
    """抖音缺字较多时关闭逐字符字体合并；繁体模式仍保留完整回退。"""
    if font_id == DOUYIN_FONT_ID and i18n.language() != "zh-TW":
        return DOUYIN_FAST_STYLE
    return DEFAULT_FONT_STYLE


def _widget_uses_system_font(widget: QWidget | None) -> bool:
    """动态数据、传统字形和 Emoji 控件固定使用系统字体，避免缺字空白。"""
    if widget is None:
        return False
    try:
        if widget.property("wmFontSafe"):
            return True
        if widget.objectName() in SYSTEM_FONT_SAFE_OBJECT_NAMES:
            return True
        if isinstance(widget, (QComboBox, QTextEdit, QTableWidget, QStatusBar)):
            return True
        if isinstance(widget, QListWidget) and widget.objectName() != "EffectList":
            return True

        parent = widget.parent()
        while parent is not None:
            if isinstance(parent, (QComboBox, QStatusBar, QTableWidget)):
                return True
            if isinstance(parent, QListWidget) and parent.objectName() != "EffectList":
                return True
            parent = parent.parent()
    except RuntimeError:
        return False
    return False


def _font_target_for_widget(
    widget: QWidget | None,
    families: list[str],
    style_strategy: QFont.StyleStrategy,
    safe_families: list[str] | None,
) -> tuple[list[str], QFont.StyleStrategy, bool]:
    if safe_families and _widget_uses_system_font(widget):
        # 安全控件也必须沿用 NoFontMerging：切回默认合并策略会在首次 setFont 时
        # 重新触发 Qt/DirectWrite 的全局缺字回退枚举，造成数秒卡顿。
        return list(safe_families), DOUYIN_FAST_STYLE, True
    return list(families), style_strategy, False


def _apply_font_to_widget(
    widget: QWidget,
    families: list[str],
    style_strategy: QFont.StyleStrategy,
) -> None:
    font = widget.font()
    font.setFamilies(list(families))
    font.setStyleStrategy(style_strategy)
    widget.setFont(font)


def _apply_font_to_item_view(
    view: QWidget,
    families: list[str],
    style_strategy: QFont.StyleStrategy,
) -> None:
    if isinstance(view, QTableWidget):
        for row in range(view.rowCount()):
            for column in range(view.columnCount()):
                item = view.item(row, column)
                if item is None:
                    continue
                font = item.font()
                if font.families() == families and font.styleStrategy() == style_strategy:
                    continue
                font.setFamilies(list(families))
                font.setStyleStrategy(style_strategy)
                item.setFont(font)
    elif isinstance(view, QListWidget):
        for row in range(view.count()):
            item = view.item(row)
            if item is None:
                continue
            font = item.font()
            if font.families() == families and font.styleStrategy() == style_strategy:
                continue
            font.setFamilies(list(families))
            font.setStyleStrategy(style_strategy)
            item.setFont(font)


def _connect_safe_item_view_fonts(view: QWidget) -> None:
    if not isinstance(view, (QTableWidget, QListWidget)):
        return
    model = view.model()
    if model is None or getattr(view, "_wm_font_model_connected", False):
        return
    view._wm_font_model_connected = True

    def refresh_items(*_args):
        try:
            if _ACTIVE_FONT_POLICY.get("style_strategy") != DOUYIN_FAST_STYLE:
                return
            _apply_font_to_item_view(view, SYSTEM_SAFE_FONT_FAMILIES, DOUYIN_FAST_STYLE)
        except RuntimeError:
            try:
                model.rowsInserted.disconnect(refresh_items)
                model.modelReset.disconnect(refresh_items)
                model.dataChanged.disconnect(refresh_items)
            except RuntimeError:
                pass

    model.rowsInserted.connect(refresh_items)
    model.modelReset.connect(refresh_items)
    model.dataChanged.connect(refresh_items)
    refresh_items()


_ACTIVE_FONT_POLICY = {
    "families": list(APP_FONT_FAMILIES),
    "style_strategy": DEFAULT_FONT_STYLE,
    "safe_families": None,
}


def apply_active_font_policy_to_widget_tree(root: QWidget | None) -> None:
    """给字体切换后才懒构造的页面补一次当前字体策略。"""
    if root is None:
        return
    families = list(_ACTIVE_FONT_POLICY["families"])
    style_strategy = _ACTIVE_FONT_POLICY["style_strategy"]
    safe_families = _ACTIVE_FONT_POLICY["safe_families"]
    widgets = [root] + root.findChildren(QWidget)
    for widget in widgets:
        try:
            target_families, target_strategy, is_safe = _font_target_for_widget(
                widget, families, style_strategy, safe_families
            )
            _apply_font_to_widget(widget, target_families, target_strategy)
            if isinstance(widget, (QTableWidget, QListWidget)):
                _apply_font_to_item_view(widget, target_families, target_strategy)
                if is_safe and safe_families:
                    _connect_safe_item_view_fonts(widget)
        except RuntimeError:
            continue


def propagate_application_font(
    app: QApplication | None,
    families: list[str],
    *,
    style_strategy: QFont.StyleStrategy = DEFAULT_FONT_STYLE,
    safe_families: list[str] | None = None,
) -> None:
    """把字体族同步到已 polish 的控件、表格项和菜单动作。

    QSS 只声明 font-size 时，QStyleSheetStyle 仍可能在首次 polish 后保留旧字体族；
    仅调用 QApplication.setFont() 不会让所有已创建控件立即换族。这里只改 family，
    保留每个控件当前的像素字号、字重和 QSS 字号覆盖，避免重新解析整份样式表。
    """
    if app is None or not families:
        return

    _ACTIVE_FONT_POLICY.update(
        families=list(families),
        style_strategy=style_strategy,
        safe_families=list(safe_families) if safe_families else None,
    )

    widgets = list(app.allWidgets())
    safe_widget_ids: set[int] = set()
    for widget in widgets:
        try:
            target_families, target_strategy, is_safe = _font_target_for_widget(
                widget, families, style_strategy, safe_families
            )
            if is_safe:
                safe_widget_ids.add(id(widget))
            _apply_font_to_widget(widget, target_families, target_strategy)
        except RuntimeError:
            continue

    for widget in widgets:
        try:
            is_safe = id(widget) in safe_widget_ids
            target_families = list(safe_families) if is_safe and safe_families else list(families)
            target_strategy = DOUYIN_FAST_STYLE if is_safe and safe_families else style_strategy
            if isinstance(widget, (QTableWidget, QListWidget)):
                _apply_font_to_item_view(widget, target_families, target_strategy)
                if is_safe and safe_families:
                    _connect_safe_item_view_fonts(widget)
        except RuntimeError:
            continue

    for widget in widgets:
        try:
            is_safe = id(widget) in safe_widget_ids
            action_families = list(safe_families) if is_safe and safe_families else list(families)
            action_strategy = DOUYIN_FAST_STYLE if is_safe and safe_families else style_strategy
            for action in widget.actions():
                font = action.font()
                font.setFamilies(action_families)
                font.setStyleStrategy(action_strategy)
                action.setFont(font)
        except RuntimeError:
            continue

    tooltip_families = list(safe_families) if safe_families and style_strategy == DOUYIN_FAST_STYLE else list(families)
    tooltip_strategy = DOUYIN_FAST_STYLE if safe_families and style_strategy == DOUYIN_FAST_STYLE else style_strategy
    tooltip_font = QFont()
    tooltip_font.setFamilies(tooltip_families)
    tooltip_font.setStyleStrategy(tooltip_strategy)
    QToolTip.setFont(tooltip_font)


FONT_SIZE_SCALE_PX = 3
_FONT_SIZE_PX_RE = re.compile(r"(font-size\s*:\s*)(\d+)px", re.IGNORECASE)


def scale_qss_font_sizes(qss: str, delta_px: int = FONT_SIZE_SCALE_PX) -> str:
    """集中放大 QSS 字号，避免在几十个控件规则里逐处改值后漏改。"""
    if not delta_px:
        return qss

    def _replace(match: re.Match[str]) -> str:
        return f"{match.group(1)}{int(match.group(2)) + delta_px}px"

    return _FONT_SIZE_PX_RE.sub(_replace, qss)


def build_application_stylesheet(
    family: str | None = None,
    fallback_families: list[str] | tuple[str, ...] = (),
) -> str:
    # 字体族只通过 QApplication.setFont(QFont.setFamilies()) 下发。
    # 旧实现把字体列表追加到全局 QSS，切换装饰字体时会让 QStyleSheetStyle 对整棵
    # 控件树重新做字体匹配；本机大字体首次应用时可阻塞数十秒。QSS 只保留字号、
    # 字重和颜色，避免字体切换触发整份样式表重新解析。
    del family, fallback_families
    return scale_qss_font_sizes(STYLE_QSS)


def load_application_icon() -> QIcon:
    if APP_ICON_PATH.is_file():
        return QIcon(str(APP_ICON_PATH))
    return QIcon()


def configure_windows_app_user_model_id() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            WINDOWS_APP_USER_MODEL_ID
        )
    except Exception:
        # 任务栏分组 ID 只影响 Windows Shell 呈现；失败时仍可使用窗口图标。
        pass


def build_batch_queue_icon() -> QIcon:
    pixmap = QPixmap(40, 40)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)

    painter.setPen(QPen(QColor("#7dd3fc"), 2.0))
    painter.setBrush(QColor("#bae6fd"))
    painter.drawRoundedRect(6, 11, 23, 23, 5, 5)

    painter.setPen(QPen(QColor("#0284c7"), 2.0))
    painter.setBrush(QColor("#ffffff"))
    painter.drawRoundedRect(11, 7, 23, 26, 5, 5)

    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor("#0284c7"))
    for y in (14, 21, 28):
        painter.drawEllipse(15, y - 2, 4, 4)

    painter.setPen(QPen(QColor("#0369a1"), 1.8, Qt.SolidLine, Qt.RoundCap))
    for y in (14, 21, 28):
        painter.drawLine(22, y, 29, y)
    painter.end()
    return QIcon(pixmap)


def configure_application_font(app: QApplication, settings: dict | None = None) -> QFont:
    # “默认字体”合并微软雅黑；抖音、阿里、思源仍作为用户可切换候选保留。
    saved_choice = (settings or {}).get("font_family", "auto")
    if i18n.language() == "zh-TW":
        # 繁体模式默认使用隱藏在下拉框之外的顏體楷書繁體；用户手动选择其他字体后，
        # 设置里会保存可见字体 id，启动时仍尊重该选择。
        font_choice = (
            "yan_kai_traditional"
            if str(saved_choice or "auto") in {"auto", "yan_kai_traditional"}
            else normalize_font_choice(saved_choice)
        )
    elif str(saved_choice) == "yan_kai_traditional":
        # 离开繁体模式后不把语言专用字体残留在简体/英文界面。
        font_choice = "auto"
    else:
        font_choice = normalize_font_choice(saved_choice)
    # 启动阶段只使用持久化缓存；未缓存的字体检查推迟到首次展开字体下拉框，
    # 避免 QRawFont 读取大字体文件拖慢首窗。
    if not font_supports_ui_text(get_font_profile(font_choice), probe=False):
        font_choice = "auto"
    if isinstance(settings, dict):
        settings["font_family"] = font_choice
    selected_family = resolve_font_family(font_choice)
    ensure_font_loaded(font_choice, selected_family)
    font_families = application_font_families(font_choice, selected_family)
    font_strategy = font_style_strategy_for_choice(font_choice)
    app_font = QFont()
    if font_families:
        app_font.setFamilies(font_families)
    elif sys.platform != "win32":
        app_font.setFamilies(APP_FONT_FAMILIES)
    app_font.setStyleStrategy(font_strategy)
    app_font.setPointSize(12)
    app.setFont(app_font)
    app.setStyleSheet(build_application_stylesheet())
    propagate_application_font(
        app,
        font_families,
        style_strategy=font_strategy,
        safe_families=SYSTEM_SAFE_FONT_FAMILIES if font_strategy == DOUYIN_FAST_STYLE else None,
    )
    return app_font


STYLE_QSS = """
QWidget { font-size: 16px; color: #1f2937; }
QMainWindow, QDialog { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #fbfdff, stop:0.58 #f3f6ff, stop:1 #edf7ff); }
QWidget#CentralRoot, QWidget#CentralBody, QStackedWidget { background: transparent; }
QScrollArea, QScrollArea > QWidget, QScrollArea > QWidget > QWidget { background: transparent; }
QFrame#Card { background: rgba(255, 255, 255, 0.96); border: 1px solid #e0e6f4; border-radius: 16px; }
QLabel#Title { font-size: 30px; font-weight: 850; color: #0c4a6e; }
QLabel#BrandEnglish { color: #0284c7; background: transparent; font-size: 15px; font-weight: 800; }
QLabel#Slogan { color: #0369a1; background: #e0f2fe; border: 1px solid #bae6fd; border-radius: 999px; padding: 4px 12px; font-size: 15px; font-weight: 800; }
QLabel#Subtitle { color: #667085; font-size: 15px; }
QLabel#SectionTitle { font-size: 20px; font-weight: 800; color: #1e293b; }
QLabel#Hint { color: #6b7280; font-size: 14px; }
QLabel#RatioHint { color: #0369a1; font-size: 12px; font-weight: 650; padding-left: 2px; padding-right: 2px; }
QPushButton { background: #ffffff; border: 1px solid #cfe7f5; border-radius: 11px; padding: 8px 15px; color: #0369a1; font-size: 15px; font-weight: 650; }
QPushButton:hover { border-color: #38bdf8; background: #f0f9ff; color: #075985; }
QPushButton:pressed { background: #e0f2fe; border-color: #0284c7; }
QPushButton#Primary { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #0891b2, stop:1 #0369a1); border: 1px solid #0e7490; color: white; font-weight: 750; padding: 9px 18px; font-size: 16px; }
QPushButton#Primary:hover { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #0e7490, stop:1 #075985); border-color: #075985; color: white; }
QPushButton#Primary:pressed { background: #075985; border-color: #075985; color: white; }
QPushButton#CategoryCard { text-align: center; background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #e8f7ff, stop:1 #bfe6ff); border: 1px solid #8ed0f7; border-radius: 12px; padding: 7px 6px; min-height: 42px; max-height: 50px; font-size: 17px; font-weight: 750; color: #075985; }
QPushButton#CategoryCard:hover { border: 1px solid #5bb8ec; background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #d8f1ff, stop:1 #a8dcff); color: #075985; }
QLabel#FlowHintSmall { background: transparent; color: #4b5563; font-size: 14px; font-weight: 550; }
QFrame#SupportCard { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #ffffff, stop:0.62 #f0f9ff, stop:1 #e0f2fe); border: 1px solid #bae6fd; border-radius: 16px; }
QLabel#SupportTitle { background: transparent; color: #1e293b; font-size: 17px; font-weight: 850; }
QLabel#SupportText { background: transparent; color: #0284c7; font-size: 14px; font-weight: 650; }
QLabel#MemeSlot { background: #f0fbff; border: 1.5px dashed #7dd3fc; border-radius: 15px; color: #0369a1; font-size: 13px; font-weight: 750; }
QPushButton#SupportButton { background: #111827; border: 1px solid #111827; color: #ffffff; font-weight: 750; padding: 6px 13px; border-radius: 9px; }
QPushButton#SupportButton:hover { background: #374151; border-color: #374151; color: #ffffff; }
QPushButton#SupportButton:pressed { background: #030712; color: #ffffff; }
QListWidget, QTableWidget, QTextEdit, QLineEdit, QComboBox { background: #ffffff; border: 1px solid #d8def0; border-radius: 10px; padding: 7px; font-size: 15px; }
QListWidget:focus, QTableWidget:focus, QTextEdit:focus, QLineEdit:focus, QComboBox:focus { border: 1px solid #0284c7; }
QListWidget::item { padding: 9px 11px; border-radius: 9px; margin: 2px; color: #334155; }
QListWidget::item:hover { background: #f0f9ff; }
QListWidget::item:selected { background: #e0f2fe; color: #0c4a6e; font-weight: 700; }
QListWidget#EffectList { background: #ffffff; border: 1px solid #cfe7f5; border-radius: 12px; padding: 4px; font-size: 15px; }
QListWidget#EffectList::item { padding: 2px; margin: 2px; border-radius: 10px; font-size: 15px; font-weight: 700; }
QListWidget#EffectList::item:hover { background: transparent; }
QListWidget#EffectList::item:selected { background: transparent; color: #075985; font-weight: 800; border: none; }
QListWidget#EffectList QScrollBar:horizontal { height: 8px; margin: 1px 8px; }
QWidget#PreviewStage { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #e0f2fe, stop:0.55 #f0f9ff, stop:1 #ecfeff); border: 1px solid #bae6fd; border-radius: 18px; }
QWidget#PreviewOverlay { background: transparent; }
QPushButton#PreviewPlayButton { background: rgba(8, 145, 178, 0.92); border: 1px solid rgba(255,255,255,0.78); color: #ffffff; border-radius: 999px; padding: 6px 14px; font-size: 13px; font-weight: 800; }
QPushButton#PreviewPlayButton:hover { background: rgba(3, 105, 161, 0.94); }
QPushButton#BarPauseButton { background: #ffffff; border: 1px solid #7dd3fc; border-radius: 999px; padding: 7px 16px; color: #0369a1; font-size: 15px; font-weight: 800; }
QPushButton#BarPauseButton:hover { background: #e0f2fe; border-color: #0284c7; color: #075985; }
QPushButton#BarPauseButton:disabled { background: #f8fafc; border-color: #dbeafe; color: #94a3b8; }
QPushButton#RandomButton { background: #f0fbff; border: 1px solid #7dd3fc; border-radius: 999px; padding: 7px 17px; color: #0369a1; font-size: 15px; font-weight: 800; }
QPushButton#RandomButton:hover { background: #e0f2fe; border-color: #0284c7; color: #075985; }
QPushButton#WallpaperEntry { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #ecfeff, stop:1 #e0f2fe); border: 1px solid #7dd3fc; border-radius: 10px; padding: 4px 13px; color: #0369a1; font-size: 14px; font-weight: 800; }
QPushButton#WallpaperEntry:hover { background: #cffafe; border-color: #0284c7; }
QFrame#InfoDivider { background: #bae6fd; max-width: 1px; min-width: 1px; border: none; }
QTableWidget { gridline-color: #e6f4fb; alternate-background-color: #f7fcff; background: #ffffff; }
QTableWidget::item:selected { background: #e0f2fe; color: #0c4a6e; }
QHeaderView::section { background: #f0f9ff; color: #0c4a6e; border: none; border-bottom: 1px solid #cfe7f5; padding: 9px; font-size: 14px; font-weight: 750; }
QProgressBar { border: 1px solid #cfe7f5; border-radius: 8px; text-align: center; height: 20px; background: #f7fcff; color: #0c4a6e; font-size: 14px; }
QProgressBar::chunk { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #38bdf8, stop:1 #0284c7); border-radius: 7px; }
QWidget#TopBar { background: rgba(255, 255, 255, 0.98); border-bottom: 1px solid #e0e6f4; }
QMenuBar { background: transparent; border: none; padding: 4px 4px 4px 0; color: #1e293b; font-size: 13px; }
QMenuBar::item { padding: 8px 13px; border-radius: 7px; background: transparent; font-size: 13px; }
QMenuBar::item:selected { background: #e0f2fe; color: #0c4a6e; }
QPushButton#LanguageButton { background: #ffffff; border: 1px solid #7dd3fc; border-radius: 10px; padding: 4px 12px; min-width: 72px; margin-left: 8px; color: #0369a1; font-size: 12px; font-weight: 750; }
QPushButton#LanguageButton:hover { background: #e0f2fe; }
QPushButton#TraditionalButton { background: #ffffff; border: 1px solid #7dd3fc; border-radius: 10px; padding: 4px 10px; min-width: 44px; color: #0369a1; font-size: 12px; font-weight: 800; }
QPushButton#TraditionalButton:hover { background: #e0f2fe; }
QPushButton#TraditionalButton:checked { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #0891b2, stop:1 #0369a1); border-color: #0e7490; color: #ffffff; }
QLabel#FontLabel { color: #0c4a6e; font-size: 14px; font-weight: 700; margin-left: 4px; }
QComboBox#FontSelector { min-width: 158px; max-width: 220px; padding: 4px 10px; font-size: 12px; font-weight: 650; }
QComboBox#FontSelector:disabled { color: #0c4a6e; background: #ffffff; border: 1px solid #bae6fd; }
QComboBox#FontSelector::drop-down { border: none; width: 0; }
QComboBox#FontSelector QAbstractItemView { font-size: 14px; padding: 4px; }
QFrame#StarBanner { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #fff7ed, stop:0.55 #ffffff, stop:1 #e0f2fe); border: 1px solid #7dd3fc; border-radius: 14px; }
QLabel#StarText { color: #0c4a6e; font-size: 15px; font-weight: 750; }
QPushButton#StarButton { background: #111827; border: 1px solid #111827; color: #ffffff; font-weight: 750; padding: 7px 14px; }
QPushButton#StarButton:hover { background: #374151; border-color: #374151; color: #ffffff; }
QMenu { background: #ffffff; border: 1px solid #d8def0; border-radius: 8px; padding: 3px; font-size: 10px; }
QMenu::item { padding: 4px 14px; border-radius: 6px; color: #334155; }
QMenu::item:selected { background: #e0f2fe; color: #0c4a6e; }
QMenu::separator { height: 1px; background: #e0e6f4; margin: 3px 8px; }
QStatusBar { background: #ffffff; border-top: 1px solid #e0e6f4; color: #667085; }
QRadioButton { padding: 5px 8px; color: #334155; }
QRadioButton::indicator { width: 16px; height: 16px; border-radius: 9px; border: 2px solid #7dd3fc; background: #ffffff; }
QRadioButton::indicator:hover { border-color: #0284c7; }
QRadioButton::indicator:checked { border: 2px solid #0284c7; background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5, stop:0 #ffffff, stop:0.36 #ffffff, stop:0.42 #0284c7, stop:1 #0284c7); }
QComboBox QAbstractItemView { background: #ffffff; border: 1px solid #cfe7f5; border-radius: 8px; padding: 4px; selection-background-color: #e0f2fe; selection-color: #0c4a6e; }
QComboBox QAbstractItemView::item:disabled { color: #94a3b8; }
QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #d8def0; border-radius: 5px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #7dd3fc; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; border: none; background: transparent; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: #d8def0; border-radius: 5px; min-width: 30px; }
QScrollBar::handle:horizontal:hover { background: #7dd3fc; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; border: none; background: transparent; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }
QToolTip { background: #ffffff; color: #0c4a6e; border: 1px solid #7dd3fc; border-radius: 6px; padding: 7px 9px; font-size: 14px; }
QFrame#ModeCard { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #ffffff, stop:1 #f0f9ff); border: 1px solid #cfe7f5; border-radius: 16px; }
QFrame#HLine { background: #e0e6f4; max-height: 1px; border: none; }
QFrame#InlineSettings { background: rgba(240, 251, 255, 0.94); border: 1px solid #bae6fd; border-radius: 12px; }
QLabel#InlineSettingLabel { background: transparent; color: #0369a1; font-size: 14px; font-weight: 800; }
QLineEdit#OutputPathEdit { min-height: 30px; padding: 5px 9px; font-size: 14px; }
QPushButton#OutputBrowseButton { min-height: 30px; padding: 5px 12px; font-size: 14px; }
QFrame#InlineSettings QRadioButton { padding: 3px 6px; font-size: 14px; }
QPushButton#AspectSuggestButton { border: 1px solid #7dd3fc; border-radius: 999px; background: #f0fbff; color: #0369a1; padding: 4px 12px; font-size: 13px; font-weight: 750; }
QPushButton#AspectSuggestButton:hover { background: #e0f2fe; border-color: #0284c7; color: #075985; }
QPushButton#CompactAction { padding: 6px 14px; font-weight: 750; }
QPushButton#BatchIconButton { text-align: center; min-height: 92px; border-radius: 16px; border: 1px solid #bae6fd; background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #f0fbff, stop:1 #e0f2fe); color: #0c4a6e; font-size: 17px; font-weight: 850; padding: 12px 16px; }
QPushButton#BatchIconButton:hover { border: 1px solid #0284c7; background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #e0f2fe, stop:1 #bae6fd); color: #075985; }
QPushButton#BatchIconButton:pressed { background: #bae6fd; border-color: #0369a1; }
QFrame#BatchEntry { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #ffffff, stop:1 #f0f9ff); border: 1px solid #cfe7f5; border-radius: 14px; }
QFrame#BatchCard { background: #f8fdff; border: 1px solid #cfe7f5; border-radius: 14px; }
QFrame#SummaryCard { background: #ffffff; border: 1px solid #e0e6f4; border-radius: 10px; }
QFrame#SummaryDivider { background: #dbeafe; max-width: 1px; min-width: 1px; }
QProgressBar#OverallBar { height: 8px; border-radius: 4px; font-size: 10px; }
QProgressBar#OverallBar::chunk { border-radius: 4px; }
QLabel#QueueEta { color: #0369a1; font-size: 11px; font-weight: 750; margin-left: 6px; }
QPushButton#QueueToolButton { padding: 3px 7px; border-radius: 9px; font-size: 12px; font-weight: 700; }
QPushButton#QueueHeaderButton { padding: 3px 10px; border-radius: 9px; font-size: 12px; font-weight: 700; }
QFrame#QueuePromoStrip { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #f0fdfa, stop:0.55 #f0f9ff, stop:1 #ecfeff); border: 1px solid #99f6e4; border-radius: 10px; }
QLabel#QueuePromoHint { background: transparent; color: #0f766e; font-size: 12px; font-weight: 800; }
QPushButton#QueuePromoLink { background: transparent; border: none; border-radius: 8px; color: #0e7490; font-size: 12px; font-weight: 750; padding: 2px 8px; }
QPushButton#QueuePromoLink:hover { background: #ccfbf1; color: #155e75; }
QLabel#QueueNotice { background: #f0f9ff; border: 1px solid #7dd3fc; border-radius: 9px; color: #075985; font-size: 12px; font-weight: 650; padding: 6px 9px; }
QTextEdit#QueueErrorPanel { background: #fff7ed; border: 1px solid #fdba74; border-radius: 9px; color: #9a3412; font-size: 12px; padding: 7px; }
QFrame#InlineDecisionBar { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #ecfeff, stop:0.58 #f0f9ff, stop:1 #fefce8); border: 1px solid #67e8f9; border-radius: 13px; }
QLabel#InlineDecisionText { background: transparent; color: #0c4a6e; font-size: 13px; font-weight: 650; }
QPushButton#InlineDecisionButton { min-height: 30px; padding: 5px 14px; border-radius: 999px; font-size: 13px; font-weight: 800; }
QPushButton#InlineDecisionPrimary { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #0891b2, stop:1 #0369a1); border: 1px solid #0e7490; color: #ffffff; min-height: 30px; padding: 5px 16px; border-radius: 999px; font-size: 13px; font-weight: 850; }
QPushButton#InlineDecisionPrimary:hover { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #0e7490, stop:1 #075985); color: #ffffff; }
QLabel#TimeEstimate { color: #075985; font-size: 13px; font-weight: 750; background: #f0fbff; border: 1px solid #bae6fd; border-radius: 999px; padding: 5px 11px; }
QLabel#DropZone { border: 2px dashed #7dd3fc; border-radius: 15px; background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #f0fbff, stop:1 #e0f2fe); color: #0369a1; font-size: 17px; font-weight: 750; padding: 14px; }
QLabel#DropZone:hover { border: 2px solid #0284c7; background: #e0f2fe; }
QLabel#ModeBadge { background: #0284c7; color: #ffffff; border-radius: 10px; padding: 4px 12px; font-weight: 800; }
QLabel#BatchBadge { background: #e0f2fe; color: #0c4a6e; border: 1px solid #7dd3fc; border-radius: 10px; padding: 4px 12px; font-weight: 800; }
QPushButton#BatchToggle { background: #ffffff; border: 1px solid #7dd3fc; color: #0369a1; font-weight: 750; padding: 7px 13px; }
QPushButton#BatchToggle:hover { background: #e0f2fe; border-color: #0284c7; }
QLabel#StatValue { font-size: 17px; font-weight: 800; color: #0c4a6e; }
QLabel#StatLabel { color: #667085; font-size: 12px; }
QListWidget#EffectList { background: #ffffff; border: 1px solid #cfe7f5; border-radius: 12px; padding: 3px; }
QListWidget#EffectList::item { padding: 0px 4px; margin: 1px; border-radius: 9px; }
QLineEdit#EffectSearch { padding: 2px 10px; font-size: 16px; border-radius: 10px; }
QLabel#CategoryPageTitle { font-size: 18px; font-weight: 850; color: #0c4a6e; background: transparent; }
QLabel#PreviewHeading { font-size: 26px; font-weight: 850; color: #075985; background: transparent; }
QLabel#CategoryName { font-size: 18px; font-weight: 850; color: #0c4a6e; background: transparent; }
QFrame#DescBox { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #f0f9ff, stop:1 #ecfeff); border: 1px solid #bae6fd; border-left: 4px solid #06b6d4; border-radius: 12px; }
QFrame#AdSlot { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #f8fbff, stop:1 #eef7ff); border: 1px dashed #93c5fd; border-radius: 10px; }
QLabel#AdSlotText { color: #7aa7c7; background: transparent; font-size: 12px; font-weight: 750; }
QLabel#CategoryDesc { font-size: 16px; color: #26324a; background: transparent; }
QLabel#CategoryMeta { font-size: 13px; color: #667085; background: transparent; }
QFrame#DescBox QPushButton { padding: 6px 14px; font-size: 15px; border-radius: 10px; }
QFrame#DescBox QPushButton#Primary { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #06b6d4, stop:0.52 #0891b2, stop:1 #0369a1); border: 1px solid #0e7490; padding: 10px 34px; font-size: 18px; border-radius: 14px; font-weight: 850; color: #ffffff; }
QFrame#DescBox QPushButton#Primary:hover { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #22d3ee, stop:0.52 #0e7490, stop:1 #075985); border-color: #075985; color: #ffffff; }
QFrame#DescBox QPushButton#Primary:pressed { background: #075985; color: #ffffff; }
QFrame#DescBox QLabel#TimeEstimate { padding: 5px 10px; font-size: 13px; }
QTableWidget { font-size: 14px; }
QTableWidget::item { padding: 6px 7px; }
QProgressBar { height: 20px; }
QProgressBar#OverallBar { height: 10px; }
QLabel#QueueStage { color: #5b6478; font-size: 14px; }
"""


def open_url(url: str) -> None:
    QDesktopServices.openUrl(QUrl(url))


class VideoFrameWidget(QWidget):
    """用 QVideoSink 帧绘制预览；外层模糊填充，中央保持视频原始比例。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._frame_image = QImage()
        self._ambient_pix = QPixmap()
        self._ambient_frame = 0
        self.setMinimumSize(1, 1)

    def set_frame(self, frame) -> None:
        image = frame.toImage()
        if image.isNull():
            return
        # QVideoFrame 可能复用底层内存，必须复制成独立 QImage 后再异步绘制。
        self._frame_image = image.copy()
        self._ambient_frame += 1
        # 模糊环境背景变化很慢，每三帧重建一次即可，避免每帧都做整幅平滑放大。
        if self._ambient_pix.isNull() or self._ambient_frame % 3 == 0:
            self._rebuild_ambient()
        self.update()

    def clear_frame(self) -> None:
        self._frame_image = QImage()
        self._ambient_pix = QPixmap()
        self._ambient_frame = 0
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_ambient_pix"):
            self._rebuild_ambient()

    def _rebuild_ambient(self) -> None:
        if self._frame_image.isNull() or self.width() <= 1 or self.height() <= 1:
            self._ambient_pix = QPixmap()
            return
        tiny = self._frame_image.scaled(48, 27, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        self._ambient_pix = QPixmap.fromImage(tiny).scaled(
            self.size(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation
        )

    def foreground_rect(self) -> QRect:
        source_size = self._frame_image.size() if not self._frame_image.isNull() else QSize(16, 9)
        scaled = source_size.scaled(self.width(), self.height(), Qt.KeepAspectRatio)
        return QRect(
            (self.width() - scaled.width()) // 2,
            (self.height() - scaled.height()) // 2,
            scaled.width(),
            scaled.height(),
        )

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        outer = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        outer_path = QPainterPath()
        outer_path.addRoundedRect(outer, 18, 18)
        painter.save()
        painter.setClipPath(outer_path)

        if self._frame_image.isNull():
            painter.fillPath(outer_path, QColor("#e0f2fe"))
        else:
            # 两侧用同一帧缩小后放大，形成低成本模糊背景，避免露出大片空白。
            if self._ambient_pix.isNull():
                self._rebuild_ambient()
            if not self._ambient_pix.isNull():
                painter.drawPixmap(self.rect(), self._ambient_pix)
            else:
                painter.fillPath(outer_path, QColor("#e0f2fe"))
            painter.fillRect(self.rect(), QColor(8, 47, 73, 34))
            edge_wash = QLinearGradient(0, 0, self.width(), 0)
            edge_wash.setColorAt(0.0, QColor(224, 242, 254, 214))
            edge_wash.setColorAt(0.18, QColor(224, 242, 254, 72))
            edge_wash.setColorAt(0.5, QColor(224, 242, 254, 0))
            edge_wash.setColorAt(0.82, QColor(224, 242, 254, 72))
            edge_wash.setColorAt(1.0, QColor(224, 242, 254, 214))
            painter.fillRect(self.rect(), edge_wash)

            target = self.foreground_rect()
            foreground_path = QPainterPath()
            foreground_path.addRoundedRect(QRectF(target).adjusted(0.5, 0.5, -0.5, -0.5), 14, 14)
            painter.fillPath(foreground_path, QColor("#0b1220"))
            painter.save()
            painter.setClipPath(foreground_path)
            painter.drawImage(target, self._frame_image)
            painter.restore()
            painter.setPen(QPen(QColor(255, 255, 255, 125), 1))
            painter.drawPath(foreground_path)

        painter.restore()
        painter.setPen(QPen(QColor("#bae6fd"), 1))
        painter.drawPath(outer_path)


class PreviewPlayer(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        # 多媒体后端较重，只在用户第一次打开效果页时加载，缩短软件启动时间。
        from PySide6.QtMultimedia import QMediaPlayer, QVideoSink

        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.video = VideoFrameWidget()
        self.poster = QLabel("点击上方效果，在此查看动态预览")
        self.poster.setAlignment(Qt.AlignCenter)
        self.poster.setStyleSheet("background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #f0f9ff,stop:1 #e0f2fe);color:#0c4a6e;border:1px solid #cfe7f5;border-radius:14px;font-size:20px;")
        layout.addWidget(self.video, 0, 0)
        layout.addWidget(self.poster, 0, 0)

        # 播放/暂停按钮由分类页底部操作条持有，避免压在预览画面上。
        self.play_pause_btn = QPushButton("暂停预览")
        self.play_pause_btn.setObjectName("BarPauseButton")
        self.play_pause_btn.setToolTip("预览会自动循环播放；点击可暂停或继续。")
        self.play_pause_btn.setEnabled(False)
        self.play_pause_btn.clicked.connect(self._toggle_playback)

        self.player = QMediaPlayer(self)
        self.video_sink = QVideoSink(self)
        self.video_sink.videoFrameChanged.connect(self._on_video_frame)
        self.player.setVideoSink(self.video_sink)
        self.player.setLoops(QMediaPlayer.Loops.Infinite)
        self.player.mediaStatusChanged.connect(self._status)
        self.player.errorOccurred.connect(self._error)
        self.player.playbackStateChanged.connect(self._playback_state_changed)
        self._media_status = QMediaPlayer.MediaStatus
        self._media_error = QMediaPlayer.Error
        self._playback_state = QMediaPlayer.PlaybackState
        self._preview_available = False
        self._poster_pix: QPixmap | None = None

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if getattr(self, "_poster_pix", None) is not None:
            self._update_poster()

    def _update_poster(self):
        if self._poster_pix is not None:
            self.poster.setPixmap(self._poster_pix.scaled(
                self.poster.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
            ))

    def load_effect(self, effect: dict) -> None:
        self.player.stop()
        self.video.clear_frame()
        preview = app_root() / effect["preview"]
        poster = app_root() / effect["poster"]
        self._preview_available = preview.exists()
        if poster.exists():
            self._poster_pix = QPixmap(str(poster))
            self._update_poster()
            self.poster.show()
        else:
            self._poster_pix = None
            self.poster.clear()
            self.poster.setText("正在准备预览…")
            self.poster.show()
        self.poster.raise_()
        if self._preview_available:
            self.play_pause_btn.setEnabled(True)
            self.play_pause_btn.setText(i18n.tr("暂停预览"))
            self.player.setSource(QUrl.fromLocalFile(str(preview)))
            self.player.play()
        else:
            self.play_pause_btn.setEnabled(False)
            self.play_pause_btn.setText(i18n.tr("预览不可用"))
            self.poster.setText(i18n.tr("预览文件缺失；仍可正常制作。"))

    def _on_video_frame(self, frame) -> None:
        self.video.set_frame(frame)
        if self.poster.isVisible():
            self.poster.hide()

    def _toggle_playback(self) -> None:
        if not self._preview_available:
            return
        if self.player.playbackState() == self._playback_state.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def _playback_state_changed(self, state) -> None:
        if state == self._playback_state.PlayingState:
            self.play_pause_btn.setText(i18n.tr("暂停预览"))
            self.play_pause_btn.setEnabled(True)
        elif state == self._playback_state.PausedState:
            self.play_pause_btn.setText(i18n.tr("继续播放"))
            self.play_pause_btn.setEnabled(True)
        elif self._preview_available:
            self.play_pause_btn.setText(i18n.tr("播放预览"))
            self.play_pause_btn.setEnabled(True)

    def _status(self, status):
        if status == self._media_status.InvalidMedia:
            self.show_message("预览暂时无法播放，制作功能不受影响。")

    def _error(self, error, error_string):
        if error != self._media_error.NoError:
            self._preview_available = False
            self.play_pause_btn.setEnabled(False)
            self.play_pause_btn.setText(i18n.tr("预览不可用"))
            self.show_message(i18n.tr("预览暂时无法播放，制作功能不受影响。"))

    def show_message(self, text: str):
        self.stop()
        self.video.clear_frame()
        self._poster_pix = None
        self.poster.clear()
        self.poster.setText(text)
        self.poster.show()
        self.poster.raise_()

    def stop(self):
        self.player.stop()


class ClickableLabel(QLabel):
    clicked = Signal()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class _MigrationBridge(QObject):
    finished = Signal(int)


HOME_TITLE_FONT_CANDIDATES = (
    ("KaiTi", ("simkai.ttf",)),
    ("STKaiti", ("STKAITI.TTF", "STKaiti.ttf")),
    ("FZXingKai-S04S", ("FZXingKai-S04S.TTF",)),
    ("STXingkai", ("STXINGKA.TTF", "STXingkai.ttf")),
)


def select_home_title_font_family() -> str:
    """选择首页艺术标题字体；只做轻量文件探测，避免启动时枚举全部字体族。"""
    if sys.platform != "win32":
        return "KaiTi"

    directories = windows_font_directories()
    for family, file_names in HOME_TITLE_FONT_CANDIDATES:
        if any((directory / file_name).is_file() for directory in directories for file_name in file_names):
            return family
    return "Microsoft YaHei UI"


class HomeTitleLabel(QLabel):
    """首页品牌主标题：楷体/行楷字形 + 蓝青渐变绘制，避免 QSS 无法做文字渐变。"""

    _zh_family = "KaiTi"
    _en_family = "Microsoft YaHei UI"

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setObjectName("Title")
        self.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.setWordWrap(False)
        self.setMinimumHeight(52)
        self._zh_family = select_home_title_font_family()
        self._en_family = "Microsoft YaHei UI"
        self.setFont(self._title_font(text))

    @staticmethod
    def _contains_chinese(text: str) -> bool:
        return any("\u4e00" <= char <= "\u9fff" for char in text)

    def _title_font(self, text: str) -> QFont:
        is_chinese = self._contains_chinese(text)
        font = QFont(self._zh_family if is_chinese else self._en_family)
        font.setPixelSize(46 if is_chinese else 36)
        font.setWeight(QFont.Weight.DemiBold if is_chinese else QFont.Weight.Bold)
        return font

    @staticmethod
    def _text_width(font: QFont, text: str) -> int:
        # offscreen/最小字体库下 QFontInfo 可能为空，QFontMetrics 会把拉丁字符也按
        # 一个全角字宽估算，导致布局最小宽度被虚假放大；此时用接近真实字体的比例兜底。
        if QFontInfo(font).family():
            return QFontMetrics(font).horizontalAdvance(text)
        return sum(
            font.pixelSize() * (1.0 if "\u4e00" <= char <= "\u9fff" else 0.56)
            for char in text
        )

    def sizeHint(self) -> QSize:
        font = self._title_font(self.text())
        metrics = QFontMetrics(font)
        width = int(self._text_width(font, self.text())) + 12
        height = metrics.height() + 10 if QFontInfo(font).family() else font.pixelSize() + 10
        return QSize(width, height)

    def paintEvent(self, event):  # noqa: N802 - Qt 命名
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)
        painter.setFont(self._title_font(self.text()))

        text_rect = self.rect()
        shadow_rect = text_rect.translated(0, 2)
        painter.setPen(QColor(23, 37, 84, 34))
        painter.drawText(shadow_rect, int(self.alignment()), self.text())

        gradient = QLinearGradient(text_rect.topLeft(), text_rect.bottomRight())
        gradient.setColorAt(0.0, QColor("#0f2f7a"))
        gradient.setColorAt(0.42, QColor("#1d4ed8"))
        gradient.setColorAt(0.72, QColor("#0284c7"))
        gradient.setColorAt(1.0, QColor("#06b6d4"))
        painter.setPen(QPen(QBrush(gradient), 0))
        painter.drawText(text_rect, int(self.alignment()), self.text())
        painter.end()


class HomePage(QWidget):
    category_selected = Signal(str)
    choose_images = Signal(str)
    batch_requested = Signal()
    output_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.mode = "single"
        self.single_path: str | None = None
        self._single_source_pixmap: QPixmap | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 12, 18, 12)
        root.setSpacing(9)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setFrameShape(QFrame.NoFrame)
        root.addWidget(self.scroll)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(2, 0, 2, 2)
        layout.setSpacing(8)

        header_row = QHBoxLayout()
        header_row.setSpacing(10)
        header_text = QVBoxLayout()
        header_text.setSpacing(3)
        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        title = HomeTitleLabel("图片动效")
        self.title = title
        self.brand_en = QLabel("pic-motion")
        self.brand_en.setObjectName("BrandEnglish")
        self.slogan = QLabel("让相册壁纸活跃起来")
        self.slogan.setObjectName("Slogan")
        title_row.addWidget(title)
        title_row.addWidget(self.brand_en, 0, Qt.AlignBottom)
        title_row.addSpacing(6)
        title_row.addWidget(self.slogan, 0, Qt.AlignBottom)
        title_row.addStretch(1)
        subtitle = QLabel("图片动效化与视频壁纸生成工具｜先选择一张图片，再挑选效果并预览；多张图片可进入批量制作。")
        subtitle.setObjectName("Subtitle")
        subtitle.setWordWrap(True)
        header_text.addLayout(title_row)
        header_text.addWidget(subtitle)
        header_row.addLayout(header_text, 1)

        support_card = QFrame()
        support_card.setObjectName("SupportCard")
        support_card.setFixedWidth(360)
        support_layout = QHBoxLayout(support_card)
        support_layout.setContentsMargins(12, 10, 12, 10)
        support_layout.setSpacing(10)

        self.meme_slot = ClickableLabel("表情包位")
        self.meme_slot.setObjectName("MemeSlot")
        self.meme_slot.setFixedSize(82, 82)
        self.meme_slot.setAlignment(Qt.AlignCenter)
        self.meme_slot.setWordWrap(True)
        self.meme_slot.setCursor(Qt.PointingHandCursor)
        self.meme_slot.setToolTip("点击打开作者 GitHub 主页；后续可在 assets/support 放入表情包。")
        self.meme_slot.clicked.connect(lambda: open_url(AUTHOR))
        support_layout.addWidget(self.meme_slot, 0, Qt.AlignVCenter)

        support_text_box = QVBoxLayout()
        support_text_box.setSpacing(3)
        support_title = QLabel("支持一下作者")
        support_title.setObjectName("SupportTitle")
        support_text = QLabel("去 GitHub 点个星星吧！")
        support_text.setObjectName("SupportText")
        support_text.setWordWrap(True)
        self.support_btn = QPushButton("打开 GitHub")
        self.support_btn.setObjectName("SupportButton")
        self.support_btn.setCursor(Qt.PointingHandCursor)
        self.support_btn.setToolTip("软件仓库测试完善后公开；当前先打开作者主页。")
        self.support_btn.clicked.connect(lambda: open_url(AUTHOR))
        support_text_box.addWidget(support_title)
        support_text_box.addWidget(support_text)
        support_text_box.addWidget(self.support_btn, 0, Qt.AlignLeft)
        support_layout.addLayout(support_text_box, 1)
        header_row.addWidget(support_card, 0, Qt.AlignTop)
        layout.addLayout(header_row)
        self.support_card = support_card
        self._meme_movie: QMovie | None = None
        self._load_support_meme()

        workspace_card = QFrame()
        workspace_card.setObjectName("ModeCard")
        workspace_layout = QVBoxLayout(workspace_card)
        workspace_layout.setContentsMargins(14, 12, 14, 12)
        workspace_layout.setSpacing(9)

        single_body = QHBoxLayout()
        single_body.setSpacing(14)
        self.single_preview = ClickableLabel("点击选择一张图片\n也可以拖入窗口或 Ctrl+V 粘贴")
        self.single_preview.setObjectName("DropZone")
        self.single_preview.setMinimumSize(460, 340)
        self.single_preview.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.single_preview.setAlignment(Qt.AlignCenter)
        self.single_preview.clicked.connect(lambda: self._choose_images("single"))
        single_body.addWidget(self.single_preview, 2)

        single_right_widget = QWidget()
        single_right_widget.setMinimumWidth(380)
        single_right = QVBoxLayout(single_right_widget)
        single_right.setContentsMargins(0, 0, 0, 0)
        single_right.setSpacing(8)
        self.single_file_label = QLabel("尚未选择图片")
        self.single_file_label.setWordWrap(True)
        self.single_file_label.setObjectName("Hint")
        self.single_file_label.setProperty("wmFontSafe", True)
        single_right.addWidget(self.single_file_label)

        single_btn_row = QHBoxLayout()
        single_btn_row.setSpacing(8)
        self.single_choose_btn = QPushButton("选择图片")
        self.single_choose_btn.setObjectName("Primary")
        self.single_choose_btn.setFixedHeight(36)
        self.single_choose_btn.clicked.connect(lambda: self._choose_images("single"))
        self.ratio_hint_label = QLabel("（建议图片 16:9）")
        self.ratio_hint_label.setObjectName("RatioHint")
        self.ratio_hint_label.setAlignment(Qt.AlignVCenter | Qt.AlignLeft)
        self.single_remove_btn = QPushButton("移除图片")
        self.single_remove_btn.setObjectName("CompactAction")
        self.single_remove_btn.setFixedHeight(36)
        self.single_remove_btn.clicked.connect(self.remove_single)
        single_btn_row.addWidget(self.single_choose_btn)
        single_btn_row.addWidget(self.ratio_hint_label, 0, Qt.AlignVCenter)
        single_btn_row.addWidget(self.single_remove_btn)
        single_btn_row.addStretch()
        single_right.addLayout(single_btn_row)

        output_settings = QFrame()
        output_settings.setObjectName("InlineSettings")
        self.output_settings = output_settings
        settings_layout = QGridLayout(output_settings)
        settings_layout.setContentsMargins(11, 8, 11, 8)
        settings_layout.setHorizontalSpacing(9)
        settings_layout.setVerticalSpacing(6)
        settings_layout.setColumnStretch(1, 1)

        output_label = QLabel("输出目录")
        output_label.setObjectName("InlineSettingLabel")
        self.output_edit = QLineEdit()
        self.output_edit.setObjectName("OutputPathEdit")
        self.output_edit.setPlaceholderText("选择成片保存目录")
        self.output_btn = QPushButton("浏览")
        self.output_btn.setObjectName("OutputBrowseButton")
        self.output_btn.clicked.connect(self._browse_output)
        settings_layout.addWidget(output_label, 0, 0)
        settings_layout.addWidget(self.output_edit, 0, 1)
        settings_layout.addWidget(self.output_btn, 0, 2)

        resolution_label = QLabel("分辨率")
        resolution_label.setObjectName("InlineSettingLabel")
        resolution_row = QHBoxLayout()
        resolution_row.setSpacing(14)
        self.res_group = QButtonGroup(self)
        self.radio_1080 = QRadioButton("1080p")
        self.radio_720 = QRadioButton("720p")
        self.radio_1080.setChecked(True)
        self.res_group.addButton(self.radio_1080)
        self.res_group.addButton(self.radio_720)
        resolution_row.addWidget(self.radio_1080)
        resolution_row.addWidget(self.radio_720)
        resolution_row.addStretch()
        settings_layout.addWidget(resolution_label, 1, 0)
        settings_layout.addLayout(resolution_row, 1, 1, 1, 2)

        aspect_label = QLabel("比例")
        aspect_label.setObjectName("InlineSettingLabel")
        aspect_row = QHBoxLayout()
        aspect_row.setSpacing(14)
        self.aspect_group = QButtonGroup(self)
        self.radio_16x9 = QRadioButton("16:9")
        self.radio_4x3 = QRadioButton("4:3")
        self.radio_16x9.setChecked(True)
        self.aspect_group.addButton(self.radio_16x9)
        self.aspect_group.addButton(self.radio_4x3)
        aspect_row.addWidget(self.radio_16x9)
        aspect_row.addWidget(self.radio_4x3)
        aspect_row.addStretch()
        self.aspect_suggest_btn = QPushButton("检测到 4:3 图片，建议切换 4:3")
        self.aspect_suggest_btn.setObjectName("AspectSuggestButton")
        self.aspect_suggest_btn.setCursor(Qt.PointingHandCursor)
        self.aspect_suggest_btn.setFocusPolicy(Qt.NoFocus)
        self.aspect_suggest_btn.hide()
        self.aspect_suggest_btn.clicked.connect(self._apply_suggested_4x3)
        aspect_row.addWidget(self.aspect_suggest_btn)
        settings_layout.addWidget(aspect_label, 2, 0)
        settings_layout.addLayout(aspect_row, 2, 1, 1, 2)
        self.aspect_group.buttonToggled.connect(self._on_aspect_option_toggled)
        single_right.addWidget(output_settings)

        self.flow_hint = QLabel("选择图片 → 预览效果 → 点击制作；多图可使用批量队列。")
        self.flow_hint.setObjectName("FlowHintSmall")
        self.flow_hint.setWordWrap(True)
        self.flow_hint.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.flow_hint.setContentsMargins(2, 2, 2, 0)
        single_right.addWidget(self.flow_hint)
        self.update_ratio_hint()

        self.batch_entry_btn = QPushButton("批量队列\n多图逐张制作")
        self.batch_entry_btn.setObjectName("BatchIconButton")
        self.batch_entry_btn.setMinimumHeight(92)
        self.batch_entry_btn.setCursor(Qt.PointingHandCursor)
        self.batch_entry_btn.setIcon(build_batch_queue_icon())
        self.batch_entry_btn.setIconSize(QSize(38, 38))
        self.batch_entry_btn.setToolTip("多张图片共用一个效果，按队列逐张制作；点击进入批量界面。")
        self.batch_entry_btn.clicked.connect(self.batch_requested)
        single_right.addStretch()
        single_right.addWidget(self.batch_entry_btn)
        single_body.addWidget(single_right_widget, 2)
        workspace_layout.addLayout(single_body, 1)
        layout.addWidget(workspace_card)
        self.single_card = workspace_card
        self.workspace_card = workspace_card

        # 完整批量列表由独立 BatchPage 承载；首页只保留入口。批量控件延迟到
        # 第一次进入批量页或确实加入批量图片时创建，减少首屏控件数量。
        self.batch_card: QFrame | None = None
        self.batch_body: QWidget | None = None
        self.batch_list: QListWidget | None = None
        self.image_list: QListWidget | None = None
        self.add_btn: QPushButton | None = None
        self.remove_btn: QPushButton | None = None
        self.clear_btn: QPushButton | None = None

        category_card = QFrame()
        category_card.setObjectName("Card")
        category_layout = QVBoxLayout(category_card)
        category_layout.setContentsMargins(12, 10, 12, 11)
        category_layout.setSpacing(7)
        category_title_box = QVBoxLayout()
        category_title_box.setSpacing(2)
        category_title_row = QHBoxLayout()
        cat_title = QLabel("选择效果分类")
        cat_title.setObjectName("SectionTitle")
        category_title_row.addWidget(cat_title)
        category_title_row.addStretch()
        category_title_box.addLayout(category_title_row)
        cat_hint = QLabel("点击分类查看效果预览")
        cat_hint.setObjectName("Hint")
        cat_hint.setWordWrap(True)
        category_title_box.addWidget(cat_hint)
        category_layout.addLayout(category_title_box)

        grid = QGridLayout()
        self.category_grid = grid
        grid.setSpacing(7)
        for column in range(5):
            grid.setColumnStretch(column, 1)
        categories = categories_with_effects()
        # 推荐特效固定在首页分类网格第一格；其余分类保持 catalog 中的原有顺序。
        categories.sort(key=lambda item: 0 if item["name"] == "推荐特效" else 1)
        self.category_buttons = []
        normal_palette_index = 0
        for index, cat in enumerate(categories):
            is_recommended = cat["name"] == "推荐特效"
            if is_recommended:
                palette = None
            else:
                palette = MACARON_PALETTE[normal_palette_index % len(MACARON_PALETTE)]
                normal_palette_index += 1
            btn = QPushButton(i18n.tr_category_short(cat["name"]))
            btn.setObjectName("CategoryCard")
            btn.setMinimumHeight(40)
            btn.setMaximumHeight(48)
            btn.setMinimumWidth(0)
            btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            if is_recommended:
                btn.setStyleSheet(
                    "QPushButton#CategoryCard { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, "
                    "stop:0 #fb923c, stop:1 #ef4444); border:1px solid #ea580c; color:#ffffff; "
                    "font-size:19px; font-weight:850; }"
                    "QPushButton#CategoryCard:hover { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, "
                    "stop:0 #f97316, stop:1 #dc2626); border:1px solid #c2410c; color:#ffffff; }"
                    "QPushButton#CategoryCard:pressed { background:#c2410c; border:1px solid #9a3412; color:#ffffff; }"
                )
            else:
                btn.setStyleSheet(
                    "QPushButton#CategoryCard {"
                    f"background: qlineargradient(x1:0, y1:0, x2:1, y2:1, "
                    f"stop:0 {palette['start']}, stop:1 {palette['end']}); "
                    f"border:1px solid {palette['border']}; color:{palette['text']}; }}"
                    "QPushButton#CategoryCard:hover {"
                    f"background: qlineargradient(x1:0, y1:0, x2:1, y2:1, "
                    f"stop:0 {palette['hover_start']}, stop:1 {palette['hover_end']}); "
                    f"border:1px solid {palette['hover_border']}; color:{palette['text']}; }}"
                    "QPushButton#CategoryCard:pressed {"
                    f"background: qlineargradient(x1:0, y1:0, x2:1, y2:1, "
                    f"stop:0 {palette['pressed_start']}, stop:1 {palette['pressed_end']}); "
                    f"border:1px solid {palette['pressed_border']}; color:#ffffff; }}"
                )
            btn.setToolTip(cat["name"])
            btn.clicked.connect(lambda _checked=False, name=cat["name"]: self.category_selected.emit(name))
            self.category_buttons.append((btn, cat["name"]))
            grid.addWidget(btn, index // 5, index % 5)

        category_layout.addLayout(grid)
        layout.addWidget(category_card)
        self.category_card = category_card

        layout.addStretch()
        self.scroll.setWidget(content)
        self.setAcceptDrops(True)
        self._update_single_preview()

    def _load_support_meme(self):
        """读取用户后续放入 assets/support 的表情包；缺失时保留虚线图片位。"""
        support_dir = app_root() / "assets" / "support"
        candidate_names = ("meme.gif", "meme.png", "meme.jpg", "meme.jpeg", "meme.webp", "meme.bmp")
        meme_path = next((support_dir / name for name in candidate_names if (support_dir / name).is_file()), None)
        if meme_path is None:
            return

        if meme_path.suffix.lower() == ".gif":
            movie = QMovie(str(meme_path))
            if movie.isValid():
                movie.setScaledSize(QSize(82, 82))
                self.meme_slot.setMovie(movie)
                movie.start()
                self._meme_movie = movie
                return

        pixmap = QPixmap(str(meme_path))
        if not pixmap.isNull():
            self.meme_slot.setPixmap(
                pixmap.scaled(82, 82, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            )
            self.meme_slot.setText("")

    def _ensure_batch_widgets(self):
        if self.batch_card is not None:
            return

        self.batch_card = QFrame()
        self.batch_card.setObjectName("BatchCard")
        batch_layout = QVBoxLayout(self.batch_card)
        batch_layout.setContentsMargins(16, 14, 16, 14)
        batch_layout.setSpacing(10)

        self.batch_body = QWidget()
        batch_body_layout = QVBoxLayout(self.batch_body)
        batch_body_layout.setContentsMargins(0, 0, 0, 0)
        batch_body_layout.setSpacing(10)

        self.batch_list = QListWidget()
        self.batch_list.setMinimumHeight(180)
        batch_body_layout.addWidget(self.batch_list)
        self.image_list = self.batch_list

        batch_btn_row = QHBoxLayout()
        self.add_btn = QPushButton("添加多张图片")
        self.remove_btn = QPushButton("移除选中")
        self.clear_btn = QPushButton("清空列表")
        self.add_btn.clicked.connect(lambda: self._choose_images("batch"))
        self.remove_btn.clicked.connect(self.remove_selected)
        self.clear_btn.clicked.connect(self.clear_images)
        batch_btn_row.addWidget(self.add_btn)
        batch_btn_row.addWidget(self.remove_btn)
        batch_btn_row.addWidget(self.clear_btn)
        batch_btn_row.addStretch()
        batch_body_layout.addLayout(batch_btn_row)
        batch_layout.addWidget(self.batch_body)

    def _choose_images(self, mode: str):
        self.set_mode(mode)
        self.choose_images.emit(mode)

    def retranslate_categories(self):
        for button, category in getattr(self, "category_buttons", []):
            button.setText(i18n.tr_category_short(category))
            button.setToolTip(i18n.tr_category(category))

    def set_output_dir(self, value: str):
        self.output_edit.setText(str(value or "").strip())

    def output_dir_text(self) -> str:
        return self.output_edit.text().strip()

    def focus_output(self):
        self.output_edit.setFocus()

    def _browse_output(self):
        current = self.output_dir_text() or str(Path.home())
        path = QFileDialog.getExistingDirectory(self, "选择输出目录", current)
        if path:
            self.set_output_dir(path)
            self.output_changed.emit()

    def _on_aspect_option_toggled(self, _button: QRadioButton, checked: bool):
        if checked:
            self.update_ratio_hint()
            self.update_aspect_suggestion()

    def _apply_suggested_4x3(self):
        self.radio_4x3.setChecked(True)
        self.update_ratio_hint()
        self.update_aspect_suggestion()

    def update_aspect_suggestion(self):
        """单张 4:3 图片在 16:9 状态下给出一键建议；批量比例由入队前对话框统一选择。"""
        if not hasattr(self, "aspect_suggest_btn"):
            return
        should_show = False
        if self.active_mode() == "single" and self.single_path and not self.radio_4x3.isChecked():
            dimensions = read_image_dimensions(self.single_path)
            if dimensions is not None:
                width, height = dimensions
                should_show = is_close_to_four_three(width, height)
        self.aspect_suggest_btn.setVisible(should_show)
        if should_show:
            self.aspect_suggest_btn.setText(i18n.tr("检测到 4:3 图片，建议切换 4:3"))

    def update_ratio_hint(self):
        if not hasattr(self, "flow_hint"):
            return
        if self.radio_4x3.isChecked():
            self.flow_hint.setText(
                i18n.tr(
                    "选择 {ratio} 成品时，特效会按 {ratio} 画布重新排布并铺满画面；"
                    "图片居中裁切，不做模糊补边。"
                ).format(ratio="4:3")
            )
        else:
            self.flow_hint.setText(
                i18n.tr("选择图片 → 预览效果 → 点击制作；多图可使用批量队列。")
            )

    def selected_resolution(self) -> str:
        base = "1080p" if self.radio_1080.isChecked() else "720p"
        return f"{base}_4x3" if self.radio_4x3.isChecked() else base

    def set_resolution(self, key: str):
        value = str(key or "1080p")
        if value not in RESOLUTIONS:
            value = "1080p"
        is_1080 = value.startswith("1080p")
        is_4x3 = value.endswith("_4x3") or RESOLUTIONS[value].get("aspect_ratio") == "4:3"
        self.radio_1080.setChecked(is_1080)
        self.radio_720.setChecked(not is_1080)
        self.radio_16x9.setChecked(not is_4x3)
        self.radio_4x3.setChecked(is_4x3)

    def set_mode(self, mode: str):
        self.mode = "batch" if mode == "batch" else "single"
        if hasattr(self, "aspect_suggest_btn"):
            self.update_aspect_suggestion()

    def active_mode(self) -> str:
        batch_count = self.batch_list.count() if self.batch_list is not None else 0
        if self.mode == "batch" and batch_count > 0:
            return "batch"
        if self.mode == "single" and self.single_path:
            return "single"
        if batch_count > 0:
            return "batch"
        return "single"

    @staticmethod
    def _valid_image(raw: str) -> Path | None:
        path = Path(raw)
        if path.suffix.lower() in IMAGE_EXTS and path.exists():
            return path.resolve()
        return None

    def add_images(self, paths: list[str], mode: str | None = None) -> int:
        valid = []
        for raw in paths:
            path = self._valid_image(raw)
            if path is not None and str(path) not in valid:
                valid.append(str(path))
        if not valid:
            return 0

        target_mode = mode or self.mode
        if target_mode == "single" and len(valid) > 1:
            target_mode = "batch"
        self.set_mode(target_mode)

        if target_mode == "batch":
            return self._add_batch_images(valid)
        self._set_single_image(valid[0])
        return 1

    def _set_single_image(self, path_value: str):
        self.single_path = path_value
        self._update_single_preview()

    def _add_batch_images(self, paths: list[str]) -> int:
        self._ensure_batch_widgets()
        assert self.batch_list is not None
        existing = {self.batch_list.item(i).data(Qt.UserRole) for i in range(self.batch_list.count())}
        added = 0
        for value in paths:
            if value in existing:
                continue
            path = Path(value)
            item = QListWidgetItem(f"{path.name}  ·  {path.parent}")
            item.setData(Qt.UserRole, value)
            item.setToolTip(value)
            self.batch_list.addItem(item)
            existing.add(value)
            added += 1
        return added

    def image_paths(self) -> list[str]:
        if self.active_mode() == "batch":
            return self.batch_paths()
        return [self.single_path] if self.single_path else []

    def single_paths(self) -> list[str]:
        return [self.single_path] if self.single_path else []

    def batch_paths(self) -> list[str]:
        if self.batch_list is None:
            return []
        return [self.batch_list.item(i).data(Qt.UserRole) for i in range(self.batch_list.count())]

    def remove_single(self):
        self.single_path = None
        self._update_single_preview()

    def remove_selected(self):
        if self.batch_list is None:
            return
        for item in self.batch_list.selectedItems():
            self.batch_list.takeItem(self.batch_list.row(item))

    def clear_images(self):
        if self.batch_list is not None:
            self.batch_list.clear()
        self.single_path = None
        self._update_single_preview()

    def _render_single_preview(self):
        if not hasattr(self, "single_preview"):
            return
        if self._single_source_pixmap is None or self._single_source_pixmap.isNull():
            return
        available_width = max(120, self.single_preview.width() - 36)
        available_height = max(120, self.single_preview.height() - 36)
        self.single_preview.setPixmap(
            self._single_source_pixmap.scaled(
                available_width,
                available_height,
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation,
            )
        )

    def _update_single_preview(self):
        if self.single_path and Path(self.single_path).exists():
            path = Path(self.single_path)
            pixmap = QPixmap(str(path))
            if not pixmap.isNull():
                self._single_source_pixmap = pixmap
                self._render_single_preview()
            else:
                self._single_source_pixmap = None
                self.single_preview.clear()
                self.single_preview.setText("图片无法读取，请重新选择")
            self.single_file_label.setText(f"{path.name}\n{path.parent}")
            self.single_file_label.setToolTip(str(path))
        else:
            self._single_source_pixmap = None
            self.single_preview.clear()
            self.single_preview.setText("点击选择一张图片\n也可以拖入窗口或 Ctrl+V 粘贴")
            self.single_file_label.setText("尚未选择图片")
            self.single_file_label.setToolTip("")
        self.update_aspect_suggestion()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._render_single_preview()

    def _scroll_to_categories(self):
        self.scroll.ensureWidgetVisible(self.category_card, 0, 80)

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.add_images(paths, self.active_mode())
            event.acceptProposedAction()


class BatchPage(QWidget):
    back_requested = Signal()
    continue_requested = Signal()

    def __init__(self, batch_card: QWidget, parent=None):
        super().__init__(parent)
        self.batch_card = batch_card
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 16, 22, 18)
        root.setSpacing(10)

        top = QHBoxLayout()
        self.back_btn = QPushButton("← 返回首页")
        self.back_btn.clicked.connect(self.back_requested)
        self.title = QLabel("批量制作")
        self.title.setObjectName("Title")
        top.addWidget(self.back_btn)
        top.addWidget(self.title)
        top.addStretch()
        root.addLayout(top)

        hint = QLabel("添加多张图片后，选择同一个效果，队列会逐张制作；可暂停、重试、取消或移除。")
        hint.setObjectName("Subtitle")
        hint.setWordWrap(True)
        root.addWidget(hint)

        root.addWidget(batch_card, 1)

        bottom_row = QHBoxLayout()
        bottom_row.addStretch()
        self.continue_btn = QPushButton("下一步：选择效果分类")
        self.continue_btn.setObjectName("Primary")
        self.continue_btn.clicked.connect(self.continue_requested)
        bottom_row.addWidget(self.continue_btn)
        root.addLayout(bottom_row)


class ElidedLabel(QLabel):
    """单行标签：保留完整文本供测试/无障碍读取，绘制时按当前宽度省略。"""

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self._full_text = ""
        self._display_text = ""
        self._elided = False
        self.setWordWrap(False)
        if text:
            self.setText(text)

    def setText(self, text: str):
        self._full_text = text or ""
        self._update_elided_text()

    def text(self) -> str:
        return self._full_text

    def sizeHint(self) -> QSize:
        hint = super().sizeHint()
        if self._full_text:
            return QSize(self.fontMetrics().horizontalAdvance(self._full_text) + 4, hint.height())
        return hint

    def minimumSizeHint(self) -> QSize:
        hint = super().minimumSizeHint()
        return QSize(0, hint.height())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_elided_text()

    def _update_elided_text(self):
        available_width = max(0, self.width())
        if available_width <= 0 or not self._full_text:
            self._elided = False
            self._display_text = self._full_text
            super().setText(self._full_text)
            return
        elided = self.fontMetrics().elidedText(
            self._full_text, Qt.ElideRight, available_width
        )
        self._elided = elided != self._full_text
        self._display_text = elided
        super().setText(elided)


class EffectRow(QWidget):
    """顶部横向效果芯片；鼠标事件透传给 QListWidget，保留原生选择和键盘操作。"""

    @staticmethod
    def _gradient(start: str, end: str) -> str:
        return (
            "qlineargradient(x1:0, y1:0, x2:1, y2:1, "
            f"stop:0 {start}, stop:1 {end})"
        )

    def __init__(self, text: str, palette: dict, duration: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("EffectChip")
        self.palette = palette
        self.duration_text = str(duration or "")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setFixedHeight(42)

        chip_font = QFont(self.font())
        chip_font.setPixelSize(18)
        chip_font.setWeight(QFont.Weight.ExtraBold)
        self.setFont(chip_font)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 2, 10, 2)
        layout.setSpacing(8)
        self.label = ElidedLabel(text)
        self.label.setFont(chip_font)
        self.label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.label.setToolTip(text)
        self.label.setMinimumWidth(0)
        layout.addWidget(self.label, 1)

        self.duration_label = QLabel(self.duration_text)
        self.duration_label.setObjectName("EffectDuration")
        duration_font = QFont(chip_font)
        duration_font.setPixelSize(15)
        duration_font.setWeight(QFont.Weight.Bold)
        self.duration_label.setFont(duration_font)
        self.duration_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.duration_label.setAlignment(Qt.AlignCenter)
        self.duration_label.setMinimumWidth(34)
        layout.addWidget(self.duration_label, 0, Qt.AlignVCenter)

        self.full_text = text
        self.set_text(text, self.duration_text)
        self.set_selected(False)

    def set_text(self, text: str, duration: str | None = None):
        self.full_text = text
        if duration is not None:
            self.duration_text = str(duration or "")

        name_metrics = QFontMetrics(self.label.font())
        duration_metrics = QFontMetrics(self.duration_label.font())
        text_width = name_metrics.horizontalAdvance(text)
        duration_width = (
            max(34, duration_metrics.horizontalAdvance(self.duration_text) + 12)
            if self.duration_text
            else 0
        )
        layout = self.layout()
        margins = layout.contentsMargins() if layout is not None else None
        horizontal_margins = (
            margins.left() + margins.right() if margins is not None else 22
        )
        spacing = layout.spacing() if layout is not None else 8
        if not self.duration_text:
            spacing = 0
        # 加粗字重、QSS 字体回退和高 DPI 取整都会带来少量宽度误差，预留安全边距。
        content_width = text_width + duration_width + spacing + horizontal_margins + 8
        chip_width = max(126, min(360, content_width))
        self.label.setText(text)
        self.duration_label.setText(self.duration_text)
        self.duration_label.setVisible(bool(self.duration_text))
        self.setFixedWidth(chip_width)
        self.updateGeometry()
        if layout is not None:
            layout.invalidate()
            layout.activate()
        self.label._update_elided_text()

    def set_selected(self, selected: bool):
        palette = self.palette
        start = palette.get("start", palette.get("bg", "#f0fbff"))
        end = palette.get("end", palette.get("bg", "#f0fbff"))
        border = palette.get("border", "#bae6fd")
        foreground = palette.get("text", "#0369a1")
        weight = 750

        if selected:
            background = self._gradient(
                palette.get("pressed_start", palette.get("hover_start", start)),
                palette.get("pressed_end", palette.get("hover_end", end)),
            )
            border = palette.get("pressed_border", palette.get("hover_border", border))
            foreground = "#ffffff"
            weight = 850
        else:
            background = self._gradient(start, end)

        self.setStyleSheet(
            f"QWidget#EffectChip {{ background:{background}; border:1px solid {border}; "
            "border-radius:11px; }"
        )
        self.label.setStyleSheet(
            f"color:{foreground}; background:transparent; font-size:18px; font-weight:{weight};"
        )
        self.duration_label.setStyleSheet(
            f"color:{foreground}; background:transparent; font-size:15px; font-weight:800;"
        )


def format_effect_duration_short(effect: dict) -> str:
    try:
        seconds = float(effect.get("duration", 0) or 0)
    except (TypeError, ValueError):
        seconds = 0.0
    if abs(seconds - round(seconds)) < 0.05:
        return f"{int(round(seconds))}s"
    return f"{seconds:.1f}".rstrip("0").rstrip(".") + "s"


class AspectRatioStage(QWidget):
    """预览舞台铺满可用区域；视频主体的 16:9 比例由 VideoFrameWidget 内部保证。"""

    def __init__(self, child: QWidget, ratio: float = 16.0 / 9.0, parent=None):
        super().__init__(parent)
        self.setObjectName("PreviewStage")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.ratio = ratio
        self.child = child
        self.child.setParent(self)
        self.child.setMinimumSize(0, 0)
        self.child.setMaximumSize(16777215, 16777215)
        self.child.show()
        self.setMinimumHeight(220)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.child.setGeometry(0, 0, max(1, self.width()), max(1, self.height()))


class CategoryPage(QWidget):
    enqueue_requested = Signal(dict)
    back_requested = Signal()
    choose_images = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 10, 14, 12)
        root.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(10)
        self.back_btn = QPushButton("← 返回首页")
        self.back_btn.clicked.connect(self.back_requested)
        self.title = QLabel("分类")
        self.title.setObjectName("CategoryPageTitle")
        self.title.setWordWrap(False)
        self.title.setMinimumWidth(0)
        self.title.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        top.addWidget(self.back_btn)
        top.addWidget(self.title, 1)

        self.search = QLineEdit()
        self.search.setObjectName("EffectSearch")
        self.search.setFixedWidth(220)
        self.search.setFixedHeight(34)
        self.search.setPlaceholderText("搜索效果名称或标签…")
        self.search.setToolTip("搜索效果名称或标签…")
        self.search.textChanged.connect(self._filter)
        top.addWidget(self.search)

        self.choose_btn = QPushButton("选择图片")
        self.choose_btn.setToolTip("返回首页并打开图片选择窗口")
        self.choose_btn.clicked.connect(self.choose_images)
        top.addWidget(self.choose_btn)
        root.addLayout(top)

        self.effect_list = QListWidget()
        self.effect_list.setObjectName("EffectList")
        self.effect_list.setFlow(QListView.LeftToRight)
        self.effect_list.setWrapping(False)
        self.effect_list.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.effect_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.effect_list.setHorizontalScrollMode(QListWidget.ScrollPerPixel)
        self.effect_list.setFixedHeight(58)
        self.effect_list.setSpacing(2)
        self.effect_list.currentItemChanged.connect(self._selected)
        self.effect_list.itemSelectionChanged.connect(self._update_row_selection)
        root.addWidget(self.effect_list)

        self.preview_heading = QLabel("效果预览界面")
        self.preview_heading.setObjectName("PreviewHeading")
        self.preview_heading.setAlignment(Qt.AlignCenter)
        root.addWidget(self.preview_heading, 0, Qt.AlignHCenter)

        self.preview = PreviewPlayer()
        self.preview_stage = AspectRatioStage(self.preview)
        root.addWidget(self.preview_stage, 1)

        self.info_box = QFrame()
        self.info_box.setObjectName("DescBox")
        self.info_box.setFixedHeight(56)
        self.info_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        info_layout = QHBoxLayout(self.info_box)
        info_layout.setContentsMargins(12, 6, 12, 6)
        info_layout.setSpacing(10)

        # 底部不再重复显示当前效果名；顶部芯片和 tooltip 已承载名称。对象保留给
        # 搜索、测试和历史状态兼容，默认隐藏。
        self.name_label = ElidedLabel()
        self.name_label.setObjectName("CategoryName")
        self.name_label.setMinimumWidth(160)
        self.name_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        self.name_label.setParent(self.info_box)
        self.name_label.hide()

        # 说明文字保留在对象上供搜索/测试和 tooltip 使用，但不再占底部可见空间，
        # 避免与效果芯片名称、tooltip 重复。
        self.desc_label = ElidedLabel()
        self.desc_label.setObjectName("CategoryDesc")
        self.desc_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.desc_label.hide()
        self.meta_label = QLabel()
        self.meta_label.setObjectName("CategoryMeta")
        self.meta_label.setWordWrap(False)
        self.meta_label.hide()

        self.time_estimate_label = QLabel("")
        self.time_estimate_label.setObjectName("TimeEstimate")
        self.time_estimate_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.time_estimate_label.setMinimumWidth(0)
        self.time_estimate_label.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)

        left_layout = QHBoxLayout()
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(8)
        self.ad_slots: list[QFrame] = []
        self.ad_slot_labels: list[QLabel] = []
        for _index in range(2):
            ad_slot = QFrame()
            ad_slot.setObjectName("AdSlot")
            ad_slot.setMinimumHeight(38)
            ad_slot.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            ad_slot.setToolTip("预留广告位，后续可配置。")
            ad_layout = QHBoxLayout(ad_slot)
            ad_layout.setContentsMargins(10, 2, 10, 2)
            ad_label = QLabel("广告位待租")
            ad_label.setObjectName("AdSlotText")
            ad_label.setAlignment(Qt.AlignCenter)
            ad_label.setToolTip("预留广告位，后续可配置。")
            ad_layout.addWidget(ad_label)
            left_layout.addWidget(ad_slot, 1)
            self.ad_slots.append(ad_slot)
            self.ad_slot_labels.append(ad_label)
        # 左侧两个广告位只占约四成；右侧要容纳英文“Start rendering”和预计用时，
        # 给操作区更多横向空间，避免 1280×720 下按钮文字被裁切。
        info_layout.addLayout(left_layout, 2)

        right_layout = QHBoxLayout()
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(10)
        right_layout.addStretch(1)

        self.enqueue_btn = QPushButton("加入制作队列")
        self.enqueue_btn.setObjectName("Primary")
        self.enqueue_btn.setMinimumHeight(42)
        # 英文“Start rendering”在全局字号放大后约需 232px；固定下限可避免布局
        # 优先把额外空间分给弹簧而压缩主按钮文字。
        self.enqueue_btn.setMinimumWidth(232)
        self.enqueue_btn.setCursor(Qt.PointingHandCursor)
        right_layout.addWidget(self.enqueue_btn, 0, Qt.AlignVCenter)
        right_layout.addWidget(self.time_estimate_label, 0, Qt.AlignVCenter)

        right_layout.addWidget(self.preview.play_pause_btn, 0, Qt.AlignVCenter)
        self.random_btn = QPushButton("随机选择一个效果生成")
        self.random_btn.setObjectName("RandomButton")
        self.random_btn.setMinimumHeight(38)
        self.random_btn.setCursor(Qt.PointingHandCursor)
        self.random_btn.setToolTip("在当前分类或搜索结果中随机选择一个效果，并加入制作队列。")
        right_layout.addWidget(self.random_btn, 0, Qt.AlignVCenter)
        info_layout.addLayout(right_layout, 3)

        self.enqueue_btn.clicked.connect(self._enqueue)
        self.random_btn.clicked.connect(self._random_enqueue)
        root.addWidget(self.info_box)

        self.category = ""
        self.mode = "single"
        self.resolution_key = "1080p"
        self.effects: list[dict] = []
        self.visible_effects: list[dict] = []
        self.current_effect: dict | None = None
        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.timeout.connect(self._load_current_preview)

    def _make_info_divider(self) -> QFrame:
        divider = QFrame()
        divider.setObjectName("InfoDivider")
        divider.setFixedSize(1, 22)
        return divider

    def _ensure_preview(self) -> PreviewPlayer:
        return self.preview

    def _show_preview_message(self, text: str):
        self.preview.show_message(text)

    def _load_current_preview(self):
        if self.current_effect is None:
            return
        preview = self._ensure_preview()
        preview.load_effect(self.current_effect)

    def set_mode(self, mode: str):
        self.mode = "batch" if mode == "batch" else "single"
        self.enqueue_btn.setText(
            i18n.tr("加入批量制作队列" if self.mode == "batch" else "开始制作")
        )
        self.choose_btn.setText(i18n.tr("选择图片"))
        self.choose_btn.setToolTip(i18n.tr("返回首页并打开图片选择窗口"))

    def set_resolution_key(self, resolution_key: str):
        self.resolution_key = resolution_key or "1080p"
        self._refresh_time_estimate()

    def _refresh_time_estimate(self):
        if not getattr(self, "time_estimate_label", None):
            return
        if not self.current_effect:
            self.time_estimate_label.setText("")
            self.time_estimate_label.setToolTip("")
            return
        resolution = RESOLUTIONS.get(self.resolution_key, RESOLUTIONS["1080p"])
        total_seconds, _render_seconds = estimate_task_seconds(
            self.current_effect, self.resolution_key, resolution
        )
        full_time = format_duration_human(total_seconds)
        compact_time = format_duration_human(total_seconds, compact=True)
        self.time_estimate_label.setToolTip(
            i18n.tr("单张预计约 {time}（仅供参考）").format(time=full_time)
        )
        self.time_estimate_label.setText(
            i18n.tr("预计 {time}/张").format(time=compact_time)
        )

    def retranslate(self):
        # 语言切换只更新现有列表行和详情文本；不要清空重建列表，否则会重复触发
        # 选中信号、预览定时器和视频加载，造成首次切换明显卡顿。
        self.set_mode(self.mode)
        self.preview_heading.setText(i18n.tr("效果预览界面"))
        search_hint = i18n.tr("搜索效果名称或标签…")
        self.search.setPlaceholderText(search_hint)
        self.search.setToolTip(search_hint)
        if self.category:
            self.title.setText(i18n.tr_category_title(self.category))
            self.title.setToolTip(i18n.tr_category(self.category))
            self._refresh_effect_texts()
            self._refresh_detail_text()
        self._refresh_time_estimate()

    def _refresh_effect_texts(self):
        for row in range(self.effect_list.count()):
            item = self.effect_list.item(row)
            if item is None:
                continue
            effect_id = item.data(Qt.UserRole)
            effect = EFFECTS_BY_ID.get(effect_id)
            if not effect:
                continue
            short_name = i18n.tr_effect_short_name(effect["id"], effect["name"])
            duration_text = format_effect_duration_short(effect)
            description = i18n.tr(effect["description"])
            tooltip = f"{short_name} · {duration_text}\n{description}"
            item.setText(f"{short_name} {duration_text}")
            item.setToolTip(tooltip)
            row_widget = self.effect_list.itemWidget(item)
            if isinstance(row_widget, EffectRow):
                row_widget.set_text(short_name, duration_text)
                row_widget.label.setToolTip(tooltip)
                row_widget.duration_label.setToolTip(tooltip)
                row_widget.setToolTip(tooltip)
                item.setSizeHint(QSize(row_widget.width(), row_widget.height()))
        # 语言切换会改变芯片宽度；QListWidget 不会仅因内嵌控件宽度变化自动重排，
        # 这里显式刷新 item 布局，避免英文长词被旧的 item 矩形裁掉。
        for method_name in ("doItemsLayout", "scheduleDelayedItemsLayout"):
            layout_method = getattr(self.effect_list, method_name, None)
            if callable(layout_method):
                layout_method()
        self.effect_list.viewport().update()

    def _refresh_detail_text(self):
        if not self.current_effect:
            return
        effect = self.current_effect
        display_name = i18n.tr_effect_name(effect["name"])
        description = i18n.tr(effect["description"])
        self.name_label.setText(display_name)
        self.name_label.setToolTip(display_name)
        self.desc_label.setText(description)
        self.desc_label.setToolTip(description)
        self.meta_label.setText(
            i18n.tr(
                f"时长约 {effect['duration']:.0f} 秒 · 分类：{effect['category']}"
            )
        )

    def set_category(self, category: str):
        self.category = category
        self.title.setText(i18n.tr_category_title(category))
        self.title.setToolTip(i18n.tr_category(category))
        self.effects = [e for e in EFFECTS if e["category"] == category]
        self.search.clear()
        self._populate(self.effects)
        if self.effects:
            self.effect_list.setCurrentRow(0)

    def _populate(self, effects: list[dict]):
        self.visible_effects = list(effects)
        for row in range(self.effect_list.count()):
            old_item = self.effect_list.item(row)
            old_widget = self.effect_list.itemWidget(old_item) if old_item else None
            if old_widget is not None:
                self.effect_list.removeItemWidget(old_item)
                old_widget.deleteLater()
        self.effect_list.clear()
        palette = effect_palette_for_category(self.category)
        for effect in effects:
            short_name = i18n.tr_effect_short_name(effect["id"], effect["name"])
            duration_text = format_effect_duration_short(effect)
            description = i18n.tr(effect["description"])
            tooltip = f"{short_name} · {duration_text}\n{description}"
            item = QListWidgetItem(f"{short_name} {duration_text}")
            item.setData(Qt.UserRole, effect["id"])
            item.setToolTip(tooltip)
            row = EffectRow(short_name, palette, duration_text)
            item.setSizeHint(QSize(row.width(), row.height()))
            row.label.setToolTip(tooltip)
            row.duration_label.setToolTip(tooltip)
            row.setToolTip(tooltip)
            self.effect_list.addItem(item)
            self.effect_list.setItemWidget(item, row)
        if effects:
            self.effect_list.setCurrentRow(0)
        self._update_row_selection()

    def _update_row_selection(self):
        for row in range(self.effect_list.count()):
            item = self.effect_list.item(row)
            if item is None:
                continue
            widget = self.effect_list.itemWidget(item)
            if isinstance(widget, EffectRow):
                widget.set_selected(item.isSelected())

    def _filter(self, text: str):
        key = text.strip().lower()
        if not key:
            self._populate(self.effects)
            return
        filtered = []
        for effect in self.effects:
            searchable = " ".join([
                effect.get("name", ""),
                effect.get("description", ""),
                effect.get("category", ""),
                " ".join(effect.get("tags", [])),
                i18n.tr_effect_name(effect.get("name", "")),
                i18n.tr_effect_short_name(
                    effect.get("id", ""), effect.get("name", "")
                ),
                i18n.tr(effect.get("description", "")),
                i18n.tr_category(effect.get("category", "")),
            ]).lower()
            if key in searchable:
                filtered.append(effect)
        self._populate(filtered)
        if not filtered:
            self.current_effect = None
            self.preview_timer.stop()
            self.name_label.setText("没有匹配的效果")
            self.desc_label.setText("请更换关键词，或清空搜索框查看当前分类全部效果。")
            self.meta_label.setText("")
            self._show_preview_message("没有匹配的效果")

    def _selected(self, current, _previous=None):
        if current is None:
            return
        effect_id = current.data(Qt.UserRole)
        effect = EFFECTS_BY_ID.get(effect_id)
        if not effect:
            return
        self.current_effect = effect
        self._refresh_detail_text()
        self._refresh_time_estimate()
        # 连续移动列表时合并预览加载，避免每个效果都立即初始化视频。
        self.preview_timer.start(120)

    def _enqueue(self):
        if self.current_effect:
            self.enqueue_requested.emit(self.current_effect)

    def _random_enqueue(self):
        candidates = list(self.visible_effects)
        if not candidates:
            return
        current_id = (self.current_effect or {}).get("id")
        different = [effect for effect in candidates if effect.get("id") != current_id]
        effect = random.choice(different or candidates)
        for row in range(self.effect_list.count()):
            item = self.effect_list.item(row)
            if item is not None and item.data(Qt.UserRole) == effect["id"]:
                self.effect_list.setCurrentRow(row)
                break
        self.current_effect = effect
        self._enqueue()

    def stop_preview(self):
        self.preview_timer.stop()
        if self.preview is not None:
            self.preview.stop()


def format_duration_human(seconds: float | int | None, *, compact: bool = False) -> str:
    total = int(max(0, round(float(seconds or 0))))
    if total < 60:
        key = "{n}秒" if compact else "{n} 秒"
        return i18n.tr(key).format(n=total)
    minutes, seconds_left = divmod(total, 60)
    if minutes < 60:
        key = "{m}分{s}秒" if compact else "{m} 分 {s} 秒"
        return i18n.tr(key).format(m=minutes, s=seconds_left)
    hours, minutes_left = divmod(minutes, 60)
    key = "{h}小时{m}分" if compact else "{h} 小时 {m} 分"
    return i18n.tr(key).format(h=hours, m=minutes_left)


class QueuePage(QWidget):
    back_requested = Signal()
    open_folder_requested = Signal(str)
    open_logs_requested = Signal()

    def __init__(self, queue: TaskQueue, parent=None):
        super().__init__(parent)
        self.queue = queue
        self._row_by_id: dict[str, int] = {}
        self._progress_bars: dict[str, QProgressBar] = {}
        self._stage_labels: dict[str, QLabel] = {}
        self._action_buttons: dict[str, QPushButton] = {}
        self._structure_signature = None

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 12, 20, 12)
        root.setSpacing(7)

        header_row = QHBoxLayout()
        self.back_btn = QPushButton("← 返回首页")
        self.back_btn.clicked.connect(self.back_requested)
        title = QLabel("制作队列")
        title.setObjectName("Title")
        header_row.addWidget(self.back_btn)
        header_row.addWidget(title)
        header_row.addStretch()
        self.error_btn = QPushButton("失败原因")
        self.open_btn = QPushButton("成品文件夹")
        self.logs_btn = QPushButton("日志")
        for header_btn in (self.error_btn, self.open_btn, self.logs_btn):
            header_btn.setObjectName("QueueHeaderButton")
            header_btn.setFixedHeight(30)
            header_btn.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        header_row.addWidget(self.error_btn)
        header_row.addWidget(self.open_btn)
        header_row.addWidget(self.logs_btn)
        root.addLayout(header_row)

        self.promo_strip = QFrame()
        self.promo_strip.setObjectName("QueuePromoStrip")
        promo_layout = QHBoxLayout(self.promo_strip)
        promo_layout.setContentsMargins(10, 3, 10, 3)
        promo_layout.setSpacing(6)
        promo_hint = QLabel("更多：")
        promo_hint.setObjectName("QueuePromoHint")
        self.promo_tools_btn = QPushButton("更多工具")
        self.promo_home_btn = QPushButton("个人主页")
        for promo_btn, tooltip, url in (
            (self.promo_tools_btn, "打开作者的工具与项目列表", AUTHOR_TOOLS_URL),
            (self.promo_home_btn, "打开作者个人主页", AUTHOR_HOME_URL),
        ):
            promo_btn.setObjectName("QueuePromoLink")
            promo_btn.setCursor(Qt.PointingHandCursor)
            promo_btn.setToolTip(tooltip)
            promo_btn.clicked.connect(lambda _checked=False, target=url: open_url(target))
        promo_layout.addWidget(promo_hint)
        promo_layout.addWidget(self.promo_tools_btn)
        promo_layout.addWidget(self.promo_home_btn)
        promo_layout.addStretch(1)
        self.promo_strip.hide()
        root.addWidget(self.promo_strip)

        hint = QLabel("顺序制作；可暂停、取消、重试或移除。")
        hint.setObjectName("Subtitle")
        root.addWidget(hint)

        self.summary_card = QFrame()
        self.summary_card.setObjectName("SummaryCard")
        summary_layout = QHBoxLayout(self.summary_card)
        summary_layout.setContentsMargins(10, 3, 10, 3)
        summary_layout.setSpacing(10)

        self.stats_row = QHBoxLayout()
        self.stats_row.setSpacing(10)
        self.stat_values = {}
        for key, label in (("total", "总任务"), ("waiting", "等待中"), ("running", "制作中"), ("done", "已完成"), ("failed", "失败")):
            box = QHBoxLayout()
            box.setSpacing(3)
            value = QLabel("0")
            value.setObjectName("StatValue")
            value.setAlignment(Qt.AlignCenter)
            name = QLabel(label)
            name.setObjectName("StatLabel")
            name.setAlignment(Qt.AlignCenter)
            box.addWidget(value)
            box.addWidget(name)
            self.stats_row.addLayout(box)
            self.stat_values[key] = value
        summary_layout.addLayout(self.stats_row)

        summary_divider = QFrame()
        summary_divider.setObjectName("SummaryDivider")
        summary_divider.setFrameShape(QFrame.VLine)
        summary_layout.addWidget(summary_divider)

        overall_label = QLabel("总进度")
        overall_label.setObjectName("StatLabel")
        self.overall_bar = QProgressBar()
        self.overall_bar.setObjectName("OverallBar")
        self.overall_bar.setFixedHeight(8)
        self.overall_bar.setMinimumWidth(110)
        self.overall_bar.setRange(0, 100)
        self.overall_bar.setValue(0)
        self.overall_bar.setTextVisible(False)
        self.overall_percent = QLabel("0%")
        self.overall_percent.setFixedWidth(34)
        self.overall_percent.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.overall_eta = QLabel("")
        self.overall_eta.setObjectName("QueueEta")
        self.overall_eta.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        summary_layout.addWidget(overall_label)
        summary_layout.addWidget(self.overall_bar, 1)
        summary_layout.addWidget(self.overall_percent)
        summary_layout.addWidget(self.overall_eta)
        root.addWidget(self.summary_card)

        self.controls_layout = QHBoxLayout()
        self.controls_layout.setSpacing(6)
        controls = self.controls_layout
        self.pause_btn = QPushButton("暂停队列")
        self.cancel_btn = QPushButton("取消当前")
        self.retry_btn = QPushButton("重试所选")
        self.retry_failed_btn = QPushButton("重试失败")
        self.remove_btn = QPushButton("移除所选")
        self.clear_btn = QPushButton("清除结束")
        self.refresh_btn = QPushButton("刷新")
        control_buttons = (
            self.pause_btn, self.cancel_btn, self.retry_btn, self.retry_failed_btn,
            self.remove_btn, self.clear_btn, self.refresh_btn,
        )
        for btn in control_buttons:
            btn.setObjectName("QueueToolButton")
            btn.setFixedHeight(30)
            btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            controls.addWidget(btn, 1)
        root.addLayout(controls)

        self.notice_label = QLabel("")
        self.notice_label.setObjectName("QueueNotice")
        self.notice_label.setProperty("wmFontSafe", True)
        self.notice_label.setWordWrap(True)
        self.notice_label.hide()
        root.addWidget(self.notice_label)
        self._notice_timer = QTimer(self)
        self._notice_timer.setSingleShot(True)
        self._notice_timer.timeout.connect(self.notice_label.hide)

        self.error_panel = QTextEdit()
        self.error_panel.setObjectName("QueueErrorPanel")
        self.error_panel.setReadOnly(True)
        self.error_panel.setMaximumHeight(96)
        self.error_panel.hide()
        root.addWidget(self.error_panel)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels([
            "状态", "类型", "效果 / 图片", "分辨率", "进度 / 当前阶段", "结果 / 错误", "操作"
        ])
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setColumnWidth(0, 92)
        self.table.setColumnWidth(1, 78)
        self.table.setColumnWidth(3, 92)
        self.table.setColumnWidth(4, 300)
        self.table.setColumnWidth(6, 104)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Fixed)
        header.setSectionResizeMode(1, QHeaderView.Fixed)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        header.setSectionResizeMode(3, QHeaderView.Fixed)
        header.setSectionResizeMode(4, QHeaderView.Fixed)
        header.setSectionResizeMode(5, QHeaderView.Stretch)
        header.setSectionResizeMode(6, QHeaderView.Fixed)
        header.setStretchLastSection(False)
        self.table.doubleClicked.connect(self._open_selected)
        root.addWidget(self.table, 1)

        self.open_btn.clicked.connect(self._open_selected)
        self.error_btn.clicked.connect(self._show_error)
        self.logs_btn.clicked.connect(self.open_logs_requested)
        self.retry_btn.clicked.connect(self._retry_selected)
        self.retry_failed_btn.clicked.connect(self._retry_failed)
        self.remove_btn.clicked.connect(self._remove_selected)
        self.pause_btn.clicked.connect(self._toggle_pause)
        self.cancel_btn.clicked.connect(self._cancel_current)
        self.clear_btn.clicked.connect(self._clear_finished)
        self.refresh_btn.clicked.connect(self.refresh)
        self.queue.queue_changed.connect(self.refresh)
        self.refresh()

    def _show_notice(self, message: str, timeout_ms: int = 5000) -> None:
        self.notice_label.setText(message)
        self.notice_label.show()
        self._notice_timer.start(timeout_ms)

    def _update_promo_visibility(self, items: list[dict]) -> None:
        has_active_queue = any(
            item.get("status") in {"等待中", "制作中"} for item in items
        )
        self.promo_strip.setVisible(has_active_queue)

    def refresh(self):
        selected_job_id = None
        selected = self._selected_item()
        if selected:
            selected_job_id = selected.get("job_id")

        items = self.queue.items
        # 状态/进度变化只更新已有单元格；重建整行会让正在显示的进度控件发生不必要的替换。
        signature = tuple(
            (
                item.get("job_id"), item.get("effect", {}).get("id"),
                item.get("image"), item.get("resolution"), item.get("mode", "single"),
            )
            for item in items
        )
        if signature != self._structure_signature:
            self._rebuild_rows(items)
            self._structure_signature = signature
        else:
            self._update_rows(items)

        if selected_job_id and selected_job_id in self._row_by_id:
            self.table.selectRow(self._row_by_id[selected_job_id])
        self._update_summary(items)
        self._update_buttons()
        self._update_promo_visibility(items)

    def _rebuild_rows(self, items: list[dict]):
        self.table.setRowCount(len(items))
        self._row_by_id = {}
        self._progress_bars = {}
        self._stage_labels = {}
        self._action_buttons = {}

        for row, item in enumerate(items):
            job_id = item["job_id"]
            self._row_by_id[job_id] = row

            status_item = QTableWidgetItem(i18n.tr(item["status"]))
            self._style_status_item(status_item, item["status"])
            self.table.setItem(row, 0, status_item)

            mode_item = QTableWidgetItem("批量" if item.get("mode") == "batch" else "单文件")
            mode_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 1, mode_item)

            image_name = Path(item["image"]).name
            effect_data = item.get("effect") or {}
            effect_name = i18n.tr_effect_short_name(
                effect_data.get("id", ""), effect_data.get("name", "")
            )
            effect_image = QTableWidgetItem(f"{effect_name}\n{image_name}")
            i18n.mark_tooltip_skip(effect_image)
            effect_image.setToolTip(f"{effect_name}\n{item['image']}")
            self.table.setItem(row, 2, effect_image)

            resolution_item = QTableWidgetItem(resolution_label(item.get("resolution", "")))
            resolution_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 3, resolution_item)

            progress_cell = QWidget()
            progress_layout = QVBoxLayout(progress_cell)
            progress_layout.setContentsMargins(4, 3, 4, 3)
            progress_layout.setSpacing(2)

            bar = QProgressBar()
            bar.setFixedHeight(18)
            self._apply_bar_state(bar, item)
            progress_layout.addWidget(bar)

            stage_label = QLabel(self._stage_text(item))
            stage_label.setObjectName("QueueStage")
            stage_label.setWordWrap(True)
            stage_label.setToolTip(self._stage_tooltip(item))
            progress_layout.addWidget(stage_label)

            self.table.setCellWidget(row, 4, progress_cell)
            self._progress_bars[job_id] = bar
            self._stage_labels[job_id] = stage_label

            result_item = self._make_result_item(item)
            self.table.setItem(row, 5, result_item)

            action_btn = QPushButton(self._action_text(item))
            action_btn.clicked.connect(lambda _checked=False, jid=job_id: self._row_action(jid))
            self.table.setCellWidget(row, 6, action_btn)
            self._action_buttons[job_id] = action_btn
            self.table.setRowHeight(row, 94)

    def _update_rows(self, items: list[dict]):
        for row, item in enumerate(items):
            job_id = item["job_id"]
            status_item = self.table.item(row, 0)
            if status_item:
                status_item.setText(i18n.tr(item["status"]))
                self._style_status_item(status_item, item["status"])

            mode_item = self.table.item(row, 1)
            if mode_item:
                mode_item.setText("批量" if item.get("mode") == "batch" else "单文件")

            effect_image = self.table.item(row, 2)
            if effect_image:
                effect_data = item.get("effect") or {}
                effect_name = i18n.tr_effect_short_name(
                    effect_data.get("id", ""), effect_data.get("name", "")
                )
                effect_image.setText(f"{effect_name}\n{Path(item['image']).name}")
                effect_image.setToolTip(f"{effect_name}\n{item['image']}")

            resolution_item = self.table.item(row, 3)
            if resolution_item:
                resolution_item.setText(resolution_label(item.get("resolution", "")))

            bar = self._progress_bars.get(job_id)
            if bar:
                self._apply_bar_state(bar, item)

            stage_label = self._stage_labels.get(job_id)
            if stage_label:
                stage_label.setText(self._stage_text(item))
                stage_label.setToolTip(self._stage_tooltip(item))

            result_item = self.table.item(row, 5)
            if result_item:
                updated = self._make_result_item(item)
                result_item.setText(updated.text())
                result_item.setToolTip(updated.toolTip())
                result_item.setForeground(updated.foreground())

            action_btn = self._action_buttons.get(job_id)
            if action_btn:
                action_btn.setText(self._action_text(item))
                action_btn.setEnabled(self._action_enabled(item))

    @staticmethod
    def _timing_text(item: dict) -> str:
        if item.get("status") != "制作中" or item.get("started_at") is None:
            return ""
        elapsed_seconds = item.get("elapsed_seconds")
        if elapsed_seconds is None and item.get("started_at") is not None:
            elapsed_seconds = max(0.0, time.monotonic() - float(item["started_at"]))
        elapsed = format_duration_human(elapsed_seconds)
        eta = item.get("eta_seconds")
        if eta is None:
            return i18n.tr("已用 {elapsed} · 正在估算剩余时间").format(elapsed=elapsed)
        return i18n.tr("已用 {elapsed} · 预计剩余 {eta}").format(
            elapsed=elapsed, eta=format_duration_human(eta)
        )

    @classmethod
    def _stage_text(cls, item: dict) -> str:
        status = item.get("status")
        if status == "失败":
            return i18n.tr("失败，可查看原因")
        if status == "已取消":
            return i18n.tr("已取消")
        stage = i18n.tr(str(item.get("stage") or ""))
        timing = cls._timing_text(item)
        return f"{stage}\n{timing}" if timing else stage

    @classmethod
    def _stage_tooltip(cls, item: dict) -> str:
        return cls._stage_text(item)

    @staticmethod
    def _apply_bar_state(bar: QProgressBar, item: dict) -> None:
        status = item.get("status")
        if status == "制作中" and item.get("busy"):
            # 准备图片、复制脚本、探测编码器和加载引擎阶段没有可靠帧百分比；
            # 使用不确定进度条，避免按时间把百分比伪造成“跳到一半”。
            bar.setRange(0, 0)
            bar.setTextVisible(False)
            return
        bar.setRange(0, 100)
        bar.setTextVisible(True)
        if status in {"失败", "已取消"}:
            # 失败/取消不是完成进度，保留空白填充，避免最后一帧百分比造成误导。
            bar.setValue(0)
        else:
            bar.setValue(int(item.get("percent", 0)))
        bar.setFormat(QueuePage._bar_format(item))

    @staticmethod
    def _bar_format(item: dict) -> str:
        status = item.get("status")
        percent = int(item.get("percent", 0))
        if status == "等待中":
            return "等待中"
        if status == "已取消":
            return "已取消"
        if status == "失败":
            return "未完成"
        return f"{percent}%"

    @staticmethod
    def _style_status_item(cell: QTableWidgetItem, status: str):
        font = cell.font()
        font.setBold(True)
        cell.setFont(font)
        if status == "失败":
            cell.setForeground(Qt.red)
        elif status == "完成":
            cell.setForeground(Qt.darkGreen)
        elif status == "制作中":
            cell.setForeground(QColor("#0284c7"))
        elif status == "已取消":
            cell.setForeground(QColor("#92400e"))
        else:
            cell.setForeground(QColor("#667085"))

    @staticmethod
    def _make_result_item(item: dict) -> QTableWidgetItem:
        if item.get("error"):
            text = friendly_error(item["error"])
            cell = QTableWidgetItem(text)
            cell.setToolTip(item["error"])
            cell.setForeground(Qt.red)
            return cell
        result = item.get("result") or {}
        if result.get("output"):
            filename = Path(result["output"]).name
            text = i18n.tr("已完成：") + filename
            cell = QTableWidgetItem(text)
            i18n.mark_skip(cell)
            i18n.mark_tooltip_skip(cell)
            cell.setToolTip(str(result.get("output", "")))
            cell.setForeground(Qt.darkGreen)
            return cell
        return QTableWidgetItem("")

    @staticmethod
    def _action_text(item: dict) -> str:
        status = item.get("status")
        if status == "等待中":
            return "移除"
        if status == "制作中":
            return "取消"
        if status == "失败":
            return "重试"
        if status == "完成":
            return "打开"
        return "移除"

    @staticmethod
    def _action_enabled(item: dict) -> bool:
        status = item.get("status")
        if status == "完成":
            return bool(item.get("result"))
        return status in {"等待中", "制作中", "失败", "已取消"}

    def _update_summary(self, items: list[dict]):
        counts = {"total": len(items), "waiting": 0, "running": 0, "done": 0, "failed": 0}
        for item in items:
            status = item.get("status")
            if status == "等待中":
                counts["waiting"] += 1
            elif status == "制作中":
                counts["running"] += 1
            elif status == "完成":
                counts["done"] += 1
            elif status == "失败":
                counts["failed"] += 1
        for key, value in counts.items():
            self.stat_values[key].setText(str(value))
        def _overall_item_percent(item: dict) -> int:
            status = item.get("status")
            if status == "完成":
                return 100
            if status == "制作中" and not item.get("busy"):
                return int(item.get("percent", 0))
            return 0

        overall = round(sum(_overall_item_percent(i) for i in items) / len(items)) if items else 0
        active = next((i for i in items if i.get("status") == "制作中"), None)
        if active and active.get("busy") and overall == 0:
            self.overall_bar.setRange(0, 0)
            self.overall_percent.setText("—")
        else:
            self.overall_bar.setRange(0, 100)
            self.overall_bar.setValue(overall)
            self.overall_percent.setText(f"{overall}%")
        self.overall_eta.setText(self._overall_eta_text(items))

    @staticmethod
    def _overall_eta_text(items: list[dict]) -> str:
        active = next((item for item in items if item.get("status") == "制作中"), None)
        if active is None:
            return ""
        active_eta = active.get("eta_seconds")
        pending_seconds = sum(
            float(item.get("estimated_seconds") or 0)
            for item in items
            if item.get("status") == "等待中"
        )
        if active_eta is None and pending_seconds <= 0:
            return ""
        current_text = i18n.tr("当前预计剩余 {eta}").format(
            eta=format_duration_human(active_eta or 0)
        )
        if pending_seconds > 0:
            total_seconds = float(active_eta or 0) + pending_seconds
            return i18n.tr("{current}；队列全部完成约 {total}").format(
                current=current_text,
                total=format_duration_human(total_seconds),
            )
        return current_text

    def _selected_item(self):
        row = self.table.currentRow()
        if row < 0 or row >= len(self.queue.items):
            return None
        return self.queue.items[row]

    def _find_item(self, job_id: str):
        return next((item for item in self.queue.items if item.get("job_id") == job_id), None)

    def _update_buttons(self):
        item = self._selected_item()
        has_result = bool(item and item.get("result"))
        has_error = bool(item and item.get("error"))
        is_failed = bool(item and item["status"] == "失败")
        is_running = bool(item and item["status"] == "制作中")
        has_active = any(i["status"] in {"等待中", "制作中"} for i in self.queue.items)
        has_failed = any(i["status"] == "失败" for i in self.queue.items)
        has_finished = any(i["status"] in {"完成", "已取消"} for i in self.queue.items)

        self.open_btn.setEnabled(has_result)
        self.error_btn.setEnabled(has_error)
        self.retry_btn.setEnabled(is_failed)
        self.retry_failed_btn.setEnabled(has_failed)
        self.remove_btn.setEnabled(bool(item) and not is_running)
        self.cancel_btn.setEnabled(any(i["status"] == "制作中" for i in self.queue.items))
        self.clear_btn.setEnabled(has_finished)
        self.pause_btn.setEnabled(has_active or self.queue.paused)
        self.pause_btn.setText("继续队列" if self.queue.paused else "暂停队列")

    def _row_action(self, job_id: str):
        item = self._find_item(job_id)
        if not item:
            return
        status = item.get("status")
        if status == "等待中" or status == "已取消":
            self.queue.remove_item(job_id)
        elif status == "制作中":
            self.queue.cancel_current()
        elif status == "失败":
            self.queue.retry_job(job_id)
        elif status == "完成":
            self._open_item(item)
        self.refresh()

    def _toggle_pause(self):
        self.queue.toggle_pause()
        self.refresh()

    def _remove_selected(self):
        item = self._selected_item()
        if not item:
            return
        if item["status"] == "制作中":
            self._show_notice("正在制作的任务请先取消，再移除。")
            return
        self.error_panel.hide()
        self.queue.remove_item(item["job_id"])
        self.refresh()

    def _retry_selected(self):
        item = self._selected_item()
        if item:
            self.queue.retry_job(item["job_id"])
            self.refresh()

    def _retry_failed(self):
        self.queue.retry_failed()
        self.refresh()

    def _cancel_current(self):
        self.queue.cancel_current()
        self.refresh()

    def _clear_finished(self):
        self.queue.clear_finished()
        self.refresh()

    def _open_item(self, item: dict):
        result = item.get("result") or {}
        folder = result.get("folder") or (str(Path(result["output"]).parent) if result.get("output") else "")
        if folder:
            self.open_folder_requested.emit(folder)

    def _open_selected(self):
        item = self._selected_item()
        if not item:
            return
        if item.get("result"):
            self._open_item(item)
        elif item.get("error"):
            self._show_error()

    def _show_error(self):
        item = self._selected_item()
        if item and item.get("error"):
            self.error_panel.setPlainText(
                f"{friendly_error(item['error'])}\n\n{item['error']}"
            )
            self.error_panel.show()
            self._show_notice("失败原因已在下方展开，可重试该任务。")
        else:
            self.error_panel.hide()
            self._show_notice("请先选择一条失败任务。")


class StartupOverlay(QFrame):
    """主窗口内嵌等待层，避免同步检查时像死机，同时不创建独立弹窗。"""

    def __init__(self, parent=None):
        target_parent = parent
        if target_parent is not None and hasattr(target_parent, "centralWidget"):
            central = target_parent.centralWidget()
            if central is not None:
                target_parent = central
        super().__init__(target_parent)
        self.setObjectName("StartupOverlay")
        self.setStyleSheet(
            "QFrame#StartupOverlay { background: rgba(240, 249, 255, 0.88); border: none; }"
            "QFrame#StartupCard { background: qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            "stop:0 #f0f9ff, stop:1 #ecfeff); border: 1px solid #7dd3fc; border-radius: 16px; }"
            "QLabel#StartupTitle { color: #0c4a6e; font-size: 19px; font-weight: 850; background: transparent; }"
            "QLabel#StartupStage { color: #0369a1; font-size: 16px; font-weight: 650; background: transparent; }"
            "QProgressBar { border: 1px solid #bae6fd; border-radius: 8px; background: #e0f2fe; height: 10px; }"
            "QProgressBar::chunk { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            "stop:0 #38bdf8, stop:1 #0284c7); border-radius: 7px; }"
        )

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.addStretch(1)

        card = QFrame()
        card.setObjectName("StartupCard")
        card.setFixedWidth(390)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(22, 18, 22, 18)
        card_layout.setSpacing(11)

        self.title_label = QLabel("正在准备制作")
        self.title_label.setObjectName("StartupTitle")
        card_layout.addWidget(self.title_label)

        self.stage_label = QLabel("正在检查图片…")
        self.stage_label.setObjectName("StartupStage")
        self.stage_label.setWordWrap(True)
        card_layout.addWidget(self.stage_label)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(10)
        card_layout.addWidget(self.progress)

        outer_layout.addWidget(card, 0, Qt.AlignCenter)
        outer_layout.addStretch(1)

        self._base_stage = ""
        self._dots = 0
        self._timer = QTimer(self)
        self._timer.setInterval(220)
        self._timer.timeout.connect(self._animate_dots)

    def set_stage(self, text: str):
        self._base_stage = i18n.tr(text)
        self._dots = 0
        self.stage_label.setText(self._base_stage)

    def _animate_dots(self):
        self._dots = (self._dots + 1) % 4
        self.stage_label.setText(self._base_stage + "." * self._dots)

    def show_for(self, parent=None, stage: str | None = None, title: str | None = None):
        if title:
            self.title_label.setText(i18n.tr(title))
        if stage:
            self.set_stage(stage)
        target = parent if parent is not None else self.parent()
        if target is not None and hasattr(target, "centralWidget"):
            central = target.centralWidget()
            if central is not None:
                target = central
        if target is not None:
            self.setParent(target)
            self.setGeometry(target.rect())
        self.show()
        self.raise_()
        self._timer.start()
        QApplication.processEvents()

    def resizeEvent(self, event):
        super().resizeEvent(event)

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)


class HistoryPage(QWidget):
    open_folder_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        title = QLabel("制作历史")
        title.setObjectName("Title")
        root.addWidget(title)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["时间", "效果", "规格", "源图片", "状态", "成品路径"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setAlternatingRowColors(True)
        root.addWidget(self.table, 1)
        row = QHBoxLayout()
        open_btn = QPushButton("打开所选文件夹")
        refresh_btn = QPushButton("刷新历史")
        open_btn.clicked.connect(self._open_selected)
        refresh_btn.clicked.connect(self.refresh)
        row.addWidget(open_btn)
        row.addWidget(refresh_btn)
        row.addStretch()
        root.addLayout(row)

    def refresh(self):
        records = load_history()
        self.table.setRowCount(len(records))
        for r, item in enumerate(records):
            values = [
                item.get("time", ""), item.get("effect_name", ""),
                resolution_label(item.get("resolution", "")),
                Path(item.get("source_image", "")).name, i18n.tr_status(item.get("status", "")),
                item.get("output", ""),
            ]
            for c, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                if c in (3, 5):
                    i18n.mark_skip(cell)
                self.table.setItem(r, c, cell)

    def _open_selected(self):
        row = self.table.currentRow()
        if row < 0:
            return
        output = self.table.item(row, 5).text()
        if output:
            self.open_folder_requested.emit(str(Path(output).parent))


class FontComboBoxDelegate(QStyledItemDelegate):
    """让被禁用的缺字字体在下拉弹层中稳定显示为灰色。"""

    def paint(self, painter, option, index):
        if not (index.flags() & Qt.ItemIsEnabled):
            disabled_color = QColor("#94a3b8")
            option.palette.setColor(QPalette.Text, disabled_color)
            option.palette.setColor(QPalette.Disabled, QPalette.Text, disabled_color)
        super().paint(painter, option, index)


class FontSelectorComboBox(QComboBox):
    """首次展开字体列表时再做覆盖率检查，避免首窗后集中读取字体文件。"""

    popup_about_to_show = Signal()

    def showPopup(self) -> None:  # noqa: N802 - Qt override
        self.popup_about_to_show.emit()
        super().showPopup()


class MainWindow(QMainWindow):
    def __init__(self, settings: dict | None = None):
        super().__init__()
        # app.main() 已读取一次设置并传给主窗口；直接实例化（测试/旧入口）时才重新读取，
        # 避免同一启动过程重复解析 JSON 和系统桌面目录。
        self.settings = dict(settings) if isinstance(settings, dict) else load_settings()
        i18n.set_language(self.settings.get("language", "zh"))
        self._font_before_traditional: str | None = None
        self._traditional_font_manual = self.settings.get("font_family") not in (
            "auto",
            "yan_kai_traditional",
            None,
        )
        self.queue = TaskQueue(self)
        self.current_mode = "single"
        self.update_checker = None
        self.setWindowTitle(f"图片动效 pic-motion v{VERSION}")
        self.setWindowIcon(load_application_icon())
        self.resize(1280, 860)
        self.setMinimumSize(1080, 720)

        self.home = HomePage()
        self._batch_page: BatchPage | None = None
        self._category_page: CategoryPage | None = None
        self._queue_page: QueuePage | None = None
        self._history_page: HistoryPage | None = None
        self._startup_overlay: StartupOverlay | None = None
        self._font_loading_overlay: StartupOverlay | None = None
        self._enqueue_in_progress = False
        self._decision_loop: QEventLoop | None = None
        self._decision_result: object = None
        self._decision_shortcuts: list[QShortcut] = []
        self._force_close = False
        self._image_dimension_cache: dict[str, tuple[int, int, int, int]] = {}
        self.stack = QStackedWidget()
        self.stack.addWidget(self.home)

        central = QWidget()
        central.setObjectName("CentralRoot")
        central_layout = QVBoxLayout(central)
        central_layout.setContentsMargins(0, 0, 0, 0)
        central_layout.setSpacing(0)

        body = QWidget()
        body.setObjectName("CentralBody")
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(12, 8, 12, 0)
        body_layout.setSpacing(8)

        self.decision_bar = QFrame()
        self.decision_bar.setObjectName("InlineDecisionBar")
        decision_layout = QHBoxLayout(self.decision_bar)
        decision_layout.setContentsMargins(12, 8, 12, 8)
        decision_layout.setSpacing(10)
        self.decision_label = QLabel("")
        self.decision_label.setObjectName("InlineDecisionText")
        self.decision_label.setWordWrap(True)
        self.decision_buttons = QHBoxLayout()
        self.decision_buttons.setSpacing(8)
        decision_layout.addWidget(self.decision_label, 1)
        decision_layout.addLayout(self.decision_buttons, 0)
        self.decision_bar.hide()
        body_layout.addWidget(self.decision_bar)

        self.star_banner = QFrame()
        self.star_banner.setObjectName("StarBanner")
        star_layout = QHBoxLayout(self.star_banner)
        star_layout.setContentsMargins(14, 8, 12, 8)
        self.star_label = QLabel("来 GitHub 给我点个小星星吧 ★")
        self.star_label.setObjectName("StarText")
        self.star_btn = QPushButton("去 GitHub")
        self.star_btn.setObjectName("StarButton")
        self.star_btn.clicked.connect(lambda: open_url(AUTHOR))
        star_layout.addWidget(self.star_label, 1)
        star_layout.addWidget(self.star_btn)
        self.star_banner.hide()

        body_layout.addWidget(self.star_banner)
        body_layout.addWidget(self.stack, 1)
        central_layout.addWidget(body, 1)
        self.setCentralWidget(central)

        self.home.set_output_dir(self.settings.get("output_dir", ""))
        self.home.set_resolution(self.settings.get("resolution", "1080p"))
        self.home.radio_1080.toggled.connect(
            lambda checked: checked and self._save_output_preferences()
        )
        self.home.radio_720.toggled.connect(
            lambda checked: checked and self._save_output_preferences()
        )
        self.home.radio_16x9.toggled.connect(
            lambda checked: checked and self._save_output_preferences()
        )
        self.home.radio_4x3.toggled.connect(
            lambda checked: checked and self._save_output_preferences()
        )
        self.home.output_changed.connect(self._save_output_preferences)
        self.home.output_edit.editingFinished.connect(self._save_output_preferences)
        self.home.output_btn.clicked.connect(self._save_output_preferences)
        self.home.category_selected.connect(self.open_category)
        self.home.choose_images.connect(self.choose_images)
        self.home.batch_requested.connect(self._show_batch_page)
        self.stack.currentChanged.connect(self._on_page_changed)

        self.queue.queue_changed.connect(self._queue_changed)
        self.queue.task_progress.connect(self._task_progress)
        self.queue.task_succeeded.connect(self._task_succeeded)
        self.queue.task_failed.connect(self._task_failed)
        self.queue.all_finished.connect(self._all_finished)

        self._build_menu()
        self.statusBar().showMessage("就绪：先选择图片，再进入分类选择效果。")
        QShortcut(QKeySequence.StandardKey.Paste, self, activated=self.paste_clipboard_images)
        self.setAcceptDrops(True)
        self._migration_bridge = _MigrationBridge(self)
        self._migration_bridge.finished.connect(self._on_migration_finished)
        self._migration_thread: threading.Thread | None = None
        self._migration_timer = QTimer(self)
        self._migration_timer.setSingleShot(True)
        self._migration_timer.timeout.connect(self._start_migration_worker)
        self._migration_timer.start(1200)

        self._update_star_banner()
        if i18n.language() != "zh":
            i18n.retranslate_tree(self)
            self.home.update_ratio_hint()
            self.home.retranslate_categories()
            self._retranslate_existing_pages()
            self._update_language_button()

        # configure_application_font() 早于主窗口和菜单栏创建；窗口构造完成后补一次传播，
        # 避免 QMenuBar 等带 QSS 字号的控件停留在系统默认字体。
        app_instance = QApplication.instance()
        if app_instance is not None:
            propagate_application_font(
                app_instance,
                list(_ACTIVE_FONT_POLICY["families"]),
                style_strategy=_ACTIVE_FONT_POLICY["style_strategy"],
                safe_families=_ACTIVE_FONT_POLICY["safe_families"],
            )

    def _save_output_preferences(self, *_args):
        output_dir = self.home.output_dir_text()
        resolution = self.home.selected_resolution()
        if output_dir:
            self.settings["output_dir"] = output_dir
        self.settings["resolution"] = resolution
        save_settings(self.settings)

    @property
    def batch_page(self) -> BatchPage:
        return self._ensure_batch_page()

    @property
    def category_page(self) -> CategoryPage:
        return self._ensure_category_page()

    @property
    def queue_page(self) -> QueuePage:
        return self._ensure_queue_page()

    @property
    def history_page(self) -> HistoryPage:
        return self._ensure_history_page()

    def _ensure_batch_page(self) -> BatchPage:
        if self._batch_page is None:
            self.home._ensure_batch_widgets()
            assert self.home.batch_card is not None
            page = BatchPage(self.home.batch_card)
            self._batch_page = page
            self.stack.addWidget(page)
            page.back_requested.connect(self._back_to_home)
            page.continue_requested.connect(self._batch_continue_to_categories)
            if i18n.language() != "zh":
                i18n.retranslate_tree(page)
            apply_active_font_policy_to_widget_tree(page)
        return self._batch_page

    def _ensure_category_page(self) -> CategoryPage:
        if self._category_page is None:
            page = CategoryPage()
            self._category_page = page
            self.stack.addWidget(page)
            page.back_requested.connect(self._back_to_home)
            page.enqueue_requested.connect(self.enqueue_effect)
            page.choose_images.connect(self._category_choose_images)
            page.set_mode(self.current_mode)
            if i18n.language() != "zh":
                i18n.retranslate_tree(page)
                page.retranslate()
            apply_active_font_policy_to_widget_tree(page)
        return self._category_page

    def _category_choose_images(self):
        mode = self.current_mode
        self._back_to_home()
        # 先让首页和预览停止完成一次切换，再触发首页原选图按钮，避免效果页预览仍占用
        # 媒体表面时直接弹原生文件对话框造成卡顿。
        QTimer.singleShot(0, lambda: self._click_home_image_button(mode))

    def _click_home_image_button(self, mode: str):
        if mode == "batch":
            self.home._ensure_batch_widgets()
            if self.home.add_btn is not None:
                self.home.add_btn.click()
                return
        self.home.single_choose_btn.click()

    def _ensure_queue_page(self) -> QueuePage:
        if self._queue_page is None:
            page = QueuePage(self.queue)
            self._queue_page = page
            self.stack.addWidget(page)
            page.back_requested.connect(self._back_to_home)
            page.open_folder_requested.connect(self.open_folder)
            page.open_logs_requested.connect(
                lambda: self.open_folder(str(logs_dir()), create_missing=True)
            )
            if i18n.language() != "zh":
                page.refresh()
                i18n.retranslate_tree(page)
            apply_active_font_policy_to_widget_tree(page)
        return self._queue_page

    def _ensure_history_page(self) -> HistoryPage:
        if self._history_page is None:
            page = HistoryPage()
            self._history_page = page
            self.stack.addWidget(page)
            page.open_folder_requested.connect(self.open_folder)
            if i18n.language() != "zh":
                page.refresh()
                i18n.retranslate_tree(page)
            apply_active_font_policy_to_widget_tree(page)
        return self._history_page

    def _retranslate_existing_pages(self):
        # _toggle_language() 已对主窗口执行过一次整树翻译；这里只补各页面的动态内容。
        # 不要再对每个页面重复 retranslate_tree()，否则队列/历史表格和效果列表会被
        # 同一轮语言切换遍历多次，首次英文布局时放大主线程卡顿。
        if self._category_page is not None:
            # 轻量更新现有列表行，避免语言切换时重建效果列表和预览播放器。
            self._category_page.retranslate()

        # 可见的队列/历史页需要按新语言重建表格；隐藏页保留现有控件即可，
        # 进入页面时本来就会 refresh()。
        if self._queue_page is not None and self.stack.currentWidget() is self._queue_page:
            self._queue_page.refresh()
        if self._history_page is not None and self.stack.currentWidget() is self._history_page:
            self._history_page.refresh()

    def _show_queue_page(self):
        self.queue.warmup.start()
        page = self._ensure_queue_page()
        page.refresh()
        self.stack.setCurrentWidget(page)

    def _show_history_page(self):
        page = self._ensure_history_page()
        page.refresh()
        self.stack.setCurrentWidget(page)

    def _start_migration_worker(self):
        """启动后在后台整理旧版成品目录，避免扫描目录阻塞窗口显示。"""
        if self._migration_thread is not None and self._migration_thread.is_alive():
            return

        candidates = []
        configured = str(self.settings.get("output_dir", "") or "").strip()
        desktop_output = default_output_dir().expanduser().resolve()
        if configured:
            configured_path = Path(configured).expanduser().resolve()
            # 桌面是用户真实文件区，只处理旧版默认目录，不扫描桌面本身。
            if configured_path != desktop_output:
                candidates.append(configured_path)
        legacy_output = LEGACY_OUTPUT_DIR.expanduser().resolve()
        if legacy_output not in candidates and legacy_output != desktop_output:
            candidates.append(legacy_output)

        def work():
            moved_count = 0
            for output_root in candidates:
                try:
                    result = migrate_legacy_output_folder(output_root)
                    moved_count += len(result.get("moved", []))
                except Exception:
                    continue
            try:
                self._migration_bridge.finished.emit(moved_count)
            except RuntimeError:
                # 窗口已关闭时，后台整理线程无需再更新状态栏。
                pass

        self._migration_thread = threading.Thread(
            target=work, name="wallpaper-output-migration", daemon=True
        )
        self._migration_thread.start()

    def _on_migration_finished(self, moved_count: int):
        if moved_count:
            self.statusBar().showMessage(
                "已整理旧成品目录：成品文件夹只保留视频，辅助文件已归档到历史记录目录。",
                8000,
            )

    def _build_menu(self):
        top_bar = QWidget()
        top_bar.setObjectName("TopBar")
        self.top_bar = top_bar
        top_layout = QHBoxLayout(top_bar)
        top_layout.setContentsMargins(8, 5, 8, 5)
        top_layout.setSpacing(8)

        self.language_btn = QPushButton("English")
        self.language_btn.setObjectName("LanguageButton")
        self.language_btn.setProperty("i18n_skip", True)
        self.language_btn.setFixedWidth(108)
        self.language_btn.setFixedHeight(32)
        self.language_btn.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.language_btn.setToolTip("Switch interface language / 切换界面语言")
        self.language_btn.clicked.connect(self._toggle_language)
        top_layout.addWidget(self.language_btn)

        self.traditional_btn = QPushButton("繁體")
        self.traditional_btn.setObjectName("TraditionalButton")
        self.traditional_btn.setProperty("i18n_skip", True)
        self.traditional_btn.setCheckable(True)
        self.traditional_btn.setFixedWidth(54)
        self.traditional_btn.setFixedHeight(32)
        self.traditional_btn.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.traditional_btn.setToolTip("切换繁体中文，并默认使用顏體楷書繁體")
        self.traditional_btn.clicked.connect(self._toggle_traditional_language)
        top_layout.addWidget(self.traditional_btn)

        # 顶部只保留字体下拉框；“字体”文字标签与“默认字体”含义重复，已移除。
        self.font_combo = FontSelectorComboBox()
        self.font_combo.setObjectName("FontSelector")
        self.font_combo.setFixedHeight(32)
        self.font_combo.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        font_view = self.font_combo.view()
        font_view.setMinimumWidth(230)
        font_view.setItemDelegate(FontComboBoxDelegate(font_view))
        font_view.setStyleSheet(
            "QAbstractItemView::item:disabled { color: #94a3b8; }"
        )
        self.font_combo.currentIndexChanged.connect(self._on_font_changed)
        self.font_combo.popup_about_to_show.connect(self._schedule_font_coverage_audit)
        self.font_combo.popup_about_to_show.connect(
            lambda: apply_active_font_policy_to_widget_tree(self.font_combo)
        )
        top_layout.addWidget(self.font_combo)
        self._populate_font_selector()

        menubar = QMenuBar()
        # 使用 Qt 自绘菜单栏，保证左侧语言按钮、QSS 高度和双语切换后的布局一致。
        menubar.setNativeMenuBar(False)
        top_layout.addWidget(menubar, 1)
        self.menu_bar = menubar
        self.centralWidget().layout().insertWidget(0, top_bar)

        file_menu = menubar.addMenu("文件")
        self._action(file_menu, "选择单张图片…", lambda: self.choose_images("single"))
        self._action(file_menu, "选择多张图片（批量）…", lambda: self.choose_images("batch"))
        self._action(
            file_menu,
            "打开输出目录",
            lambda: self.open_folder(self.home.output_dir_text(), create_missing=True),
        )
        self._action(file_menu, "打开日志目录", lambda: self.open_folder(str(logs_dir()), create_missing=True))
        self._action(file_menu, "打开历史记录目录", lambda: self.open_folder(str(jobs_dir()), create_missing=True))
        file_menu.addSeparator()
        self._action(file_menu, "退出", self.close)

        view_menu = menubar.addMenu("视图")
        self._action(view_menu, "单文件制作首页", self._show_single_home)
        self._action(view_menu, "批量制作", self._show_batch_page)
        self._action(view_menu, "制作队列", self._show_queue_page)
        self._action(view_menu, "制作历史", self._show_history_page)

        tools_menu = menubar.addMenu("工具")
        self.tools_menu = tools_menu
        self.preset_share_action = self._action(
            tools_menu, "预设分享", self.show_preset_share_notice
        )
        self.slideshow_action = self._action(
            tools_menu, "背景幻灯片一键制作", self.open_slideshow_dialog
        )
        self.custom_font_action = self._action(
            tools_menu, "自制字体", self.show_custom_font_tool_notice
        )

        self.wallpaper_menu = menubar.addMenu("壁纸素材")
        self.wallpaper_view_action = self._action(
            self.wallpaper_menu,
            "查看更多壁纸",
            lambda: self.show_wallpaper_material_notice("view"),
        )
        self.wallpaper_download_action = self._action(
            self.wallpaper_menu,
            "打包下载",
            lambda: self.show_wallpaper_material_notice("download"),
        )

        help_menu = menubar.addMenu("帮助")
        self._action(help_menu, "使用说明", self.show_usage)
        self._action(help_menu, "检查更新", self.check_update)
        help_menu.addSeparator()
        feedback_menu = help_menu.addMenu("反馈与链接")
        feedback_menu.setToolTip("Bug、功能建议、邮箱和 GitHub 链接集中在这里。")
        self._action(
            feedback_menu,
            "提交 Bug / 功能建议（邮件）",
            self.send_email,
        ).setToolTip(EMAIL)
        self._action(
            feedback_menu,
            "GitHub 作者主页 / 软件仓库",
            lambda: open_url(AUTHOR),
        ).setToolTip("软件仓库测试完善后公开；当前先打开作者主页。")
        help_menu.addSeparator()
        self._action(help_menu, "导出诊断包", self.export_diagnostics)
        self._action(help_menu, "打开日志目录", lambda: self.open_folder(str(logs_dir()), create_missing=True))
        self._action(help_menu, "打开历史记录目录", lambda: self.open_folder(str(jobs_dir()), create_missing=True))
        self._action(help_menu, "关于", self.show_about)
        self._update_language_button()

    def _action(self, menu: QMenu, text: str, callback) -> QAction:
        action = QAction(text, self)
        action.triggered.connect(callback)
        menu.addAction(action)
        return action

    def _update_language_button(self):
        current_language = i18n.language()
        if hasattr(self, "language_btn"):
            self.language_btn.setText("中文" if current_language == "en" else "English")
        if hasattr(self, "traditional_btn"):
            is_traditional = current_language == "zh-TW"
            self.traditional_btn.setChecked(is_traditional)
            # 与 English/中文 按钮一致：按钮显示“点击后将切换到的语言”，而不是当前语言名。
            self.traditional_btn.setText("简体" if is_traditional else "繁體")
            if is_traditional:
                self.traditional_btn.setToolTip("返回简体中文 / Switch to Simplified Chinese")
            elif current_language == "en":
                self.traditional_btn.setToolTip(
                    "Switch to Traditional Chinese and apply Yan Kai TC font"
                )
            else:
                self.traditional_btn.setToolTip(
                    "切换繁体中文，并默认使用顏體楷書繁體"
                )

    def _schedule_font_coverage_audit(self):
        if not hasattr(self, "font_combo"):
            return
        timer = getattr(self, "_font_coverage_timer", None)
        if timer is None:
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.timeout.connect(self._audit_font_coverage)
            self._font_coverage_timer = timer
        timer.start(150)

    def _audit_font_coverage(self):
        try:
            if not hasattr(self, "font_combo"):
                return
            current_id = str(self.settings.get("font_family", "auto"))
            current_profile = get_font_profile(current_id)
            if not font_supports_ui_text(current_profile, probe=True):
                self.settings["font_family"] = "auto"
                app = QApplication.instance()
                if app is not None:
                    configure_application_font(app, self.settings)
                save_settings(self.settings)

            for profile in visible_font_profiles():
                font_supports_ui_text(profile, probe=True)
            self._populate_font_selector()
        except RuntimeError:
            # 窗口在延迟审计触发前已关闭，Qt 对象释放后无需再刷新。
            return

    def _populate_font_selector(self):
        if not hasattr(self, "font_combo"):
            return

        profiles = visible_font_profiles()
        current_id = normalize_font_choice(self.settings.get("font_family", "auto"))
        hidden_profile = None
        if (
            current_id == "yan_kai_traditional"
            and i18n.language() == "zh-TW"
            and font_profile_available(get_font_profile(current_id))
        ):
            hidden_profile = get_font_profile(current_id)
        elif not any(profile["id"] == current_id for profile in profiles):
            current_id = "auto"

        if not font_supports_ui_text(get_font_profile(current_id), probe=False):
            current_id = "auto"
            hidden_profile = None

        if hidden_profile is not None:
            profiles = [*profiles, hidden_profile]
            order = {profile["id"]: index for index, profile in enumerate(FONT_PROFILES)}
            profiles.sort(key=lambda profile: order.get(profile["id"], 999))

        profile_ids = [profile["id"] for profile in profiles]
        existing_ids = [
            self.font_combo.itemData(index)
            for index in range(self.font_combo.count())
        ]

        self.font_combo.blockSignals(True)
        if existing_ids != profile_ids:
            self.font_combo.clear()
            for profile in profiles:
                self.font_combo.addItem(i18n.tr(profile["label_zh"]), profile["id"])

        font_view = self.font_combo.view()
        for index, profile in enumerate(profiles):
            supported = font_supports_ui_text(profile, probe=False)
            label = i18n.tr(profile["label_zh"])
            if not supported:
                label += i18n.tr("（缺常用字）")
            self.font_combo.setItemText(index, label)
            item = self.font_combo.model().item(index)
            if item is not None:
                item.setEnabled(supported)
                if supported:
                    item.setData(None, Qt.ForegroundRole)
                    item.setToolTip("")
                else:
                    item.setForeground(QBrush(QColor("#94a3b8")))
                    item.setToolTip(i18n.tr(
                        "该字体缺少大量常用汉字，应用后界面可能出现空白；请安装完整字体文件。"
                    ))
            font_view.setRowHidden(index, bool(profile.get("hidden_from_selector")))

        current_index = self.font_combo.findData(current_id)
        self.font_combo.setCurrentIndex(max(0, current_index))
        self.font_combo.setEnabled(True)
        self.font_combo.blockSignals(False)
        self.font_combo.setToolTip(i18n.tr("选择界面字体；默认字体使用微软雅黑 UI，也可切换其他已安装字体。"))
        self.settings["font_family"] = current_id

    def _apply_font_choice(
        self,
        font_id: str,
        *,
        show_overlay: bool = True,
        persist: bool = True,
    ) -> bool:
        profile = get_font_profile(font_id)
        if not font_supports_ui_text(profile):
            self.statusBar().showMessage(
                i18n.tr("该字体缺少大量常用汉字，未应用；请安装完整字体文件。"),
                6000,
            )
            self._populate_font_selector()
            return False

        font_strategy = font_style_strategy_for_choice(font_id)
        use_fast_safe_fonts = font_strategy == DOUYIN_FAST_STYLE

        # 抖音在简/英模式走 NoFontMerging 快速路径；本地装饰字体仍可能触发字体匹配，
        # 继续用内嵌等待层给出反馈。
        loading_overlay = None
        needs_font_overlay = bool(
            profile.get("load_from_file")
            or (profile.get("bundled_files") and not use_fast_safe_fonts)
        )
        if show_overlay and needs_font_overlay:
            loading_overlay = getattr(self, "_font_loading_overlay", None)
            if loading_overlay is None:
                loading_overlay = StartupOverlay(self)
                self._font_loading_overlay = loading_overlay
            loading_overlay.show_for(
                self,
                "正在应用字体，首次加载可能需要几秒…",
                title="正在切换字体",
            )
            QApplication.processEvents()

        try:
            family = resolve_font_family(font_id)
            ensure_font_loaded(font_id, family)
            font_families = application_font_families(font_id, family)
            app = QApplication.instance()
            if app is not None:
                app_font = QFont()
                if font_families:
                    app_font.setFamilies(font_families)
                app_font.setStyleStrategy(font_strategy)
                app_font.setPointSize(12)
                app.setFont(app_font)
                # 字体族由 QApplication 字体承载；不要在切换时重设全局 QSS，
                # 否则 QStyleSheetStyle 会对整棵控件树重新做字体匹配。
                propagate_application_font(
                    app,
                    font_families,
                    style_strategy=font_strategy,
                    safe_families=SYSTEM_SAFE_FONT_FAMILIES if use_fast_safe_fonts else None,
                )
                QApplication.processEvents()
            self.settings["font_family"] = font_id
            if persist:
                save_settings(self.settings)
            self._refresh_layout_after_language()
            QApplication.processEvents()
            return True
        finally:
            if loading_overlay is not None:
                loading_overlay.close()

    def _on_font_changed(self, _index: int):
        font_id = str(self.font_combo.currentData() or "auto")
        if font_id == "yan_kai_traditional":
            # 该字体只由繁体语言模式自动应用，不出现在手动选择列表中。
            self._populate_font_selector()
            return
        if not self._apply_font_choice(font_id):
            return
        if i18n.language() == "zh-TW" and font_id != "yan_kai_traditional":
            self._traditional_font_manual = True

    def _set_language(self, new_language: str):
        previous_language = i18n.language()
        i18n.set_language(new_language)
        new_language = i18n.language()
        self.settings["language"] = new_language

        if new_language == "zh-TW":
            if previous_language != "zh-TW":
                self._font_before_traditional = self.settings.get("font_family", "auto")
                self._traditional_font_manual = False
            applied = self._apply_font_choice(
                "yan_kai_traditional", persist=False
            )
            if applied:
                self.settings["font_family"] = "yan_kai_traditional"
            save_settings(self.settings)
        elif previous_language == "zh-TW":
            if (
                not self._traditional_font_manual
                and self.settings.get("font_family") == "yan_kai_traditional"
            ):
                restore_font = self._font_before_traditional or "auto"
                if restore_font == "yan_kai_traditional":
                    restore_font = "auto"
                self._apply_font_choice(restore_font, persist=False)
                self.settings["font_family"] = restore_font
            self._font_before_traditional = None
            self._traditional_font_manual = False
            save_settings(self.settings)
        else:
            save_settings(self.settings)

        i18n.retranslate_tree(self)
        self.home.update_ratio_hint()
        self._update_language_button()
        self._populate_font_selector()
        self.home.retranslate_categories()
        self._retranslate_existing_pages()
        self._update_star_banner()
        self.statusBar().showMessage(i18n.tr("就绪：先选择图片，再进入分类选择效果。"))
        self._schedule_layout_refresh()

    def _toggle_language(self):
        if i18n.language() == "en":
            self._set_language("zh")
        else:
            self._set_language("en")

    def _toggle_traditional_language(self):
        if i18n.language() == "zh-TW":
            self._set_language("zh")
        else:
            self._set_language("zh-TW")

    def _schedule_layout_refresh(self):
        # 翻译后文字宽高变化，部分 QLabel/布局的高度缓存不会立即失效；
        # 在下一轮事件循环强制刷新，避免用户拖动窗口后布局才恢复。
        QTimer.singleShot(0, self._refresh_layout_after_language)
        QTimer.singleShot(60, self._refresh_layout_after_language)

    def _refresh_layout_after_language(self):
        if not hasattr(self, "stack") or not self.isVisible():
            return
        try:
            # 文本 setter 已让具体控件更新 sizeHint；这里只让顶层布局递归激活一次。
            # 旧实现遍历所有子控件并逐个 invalidate/activate，会在首次英文布局时
            # 重复计算嵌套布局，放大切换卡顿。
            if self.centralWidget() is not None:
                self.centralWidget().updateGeometry()
                central_layout = self.centralWidget().layout()
                if central_layout is not None:
                    central_layout.invalidate()
                    central_layout.activate()
            self.menu_bar.updateGeometry()
            self.menu_bar.update()
            self.top_bar.updateGeometry()
            self.stack.updateGeometry()
            self.updateGeometry()
            self.update()
        except RuntimeError:
            # 窗口已关闭或底层 Qt 对象已释放时，延迟布局刷新无需再执行。
            return

    def _update_star_banner(self):
        active = any(item.get("status") in {"等待中", "制作中"} for item in self.queue.items)
        on_queue_page = (
            self._queue_page is not None
            and self.stack.currentWidget() is self._queue_page
        )
        # 队列页顶部已有极简工具/主页入口，避免同一屏重复出现 GitHub 宣传条。
        self.star_banner.setVisible(active and not on_queue_page)

    def _show_single_home(self):
        self.current_mode = "single"
        self.home.set_mode("single")
        self.stack.setCurrentWidget(self.home)

    def _show_batch_page(self):
        self.current_mode = "batch"
        self.home.set_mode("batch")
        self.stack.setCurrentWidget(self.batch_page)

    def show_preset_share_notice(self):
        self._inline_ask(
            "预设导入、导出与分享将在后续版本提供；当前先在顶部菜单保留入口。",
            [("知道了", True, "InlineDecisionPrimary")],
            default=True,
            title="预设分享",
        )

    def show_wallpaper_material_notice(self, source: str = "view"):
        if source == "download":
            message = "壁纸素材打包下载将在后续版本开放；当前仅预留入口。"
        else:
            message = "壁纸素材库将在后续版本开放；当前仅预留入口。"
        self.statusBar().showMessage(i18n.tr(message), 6000)

    def show_custom_font_tool_notice(self):
        self.statusBar().showMessage(
            i18n.tr("自制字体工具为预留位置，后续版本接入。"), 6000
        )

    def open_slideshow_dialog(self):
        # 幻灯片功能不是首屏主链路；首次点击菜单时再导入对话框和系统调用模块。
        from .slideshow_ui import SlideshowDialog

        dialog = SlideshowDialog(self.home.image_paths(), self)
        apply_active_font_policy_to_widget_tree(dialog)
        dialog.exec()

    def _batch_continue_to_categories(self):
        self.current_mode = "batch"
        self.home.set_mode("batch")
        self.stack.setCurrentWidget(self.home)
        self.home._scroll_to_categories()

    def choose_images(self, mode: str = "single"):
        mode = "batch" if mode == "batch" else "single"
        self.current_mode = mode
        self.home.set_mode(mode)
        filter_text = "图片文件 (*.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff *.avif);;所有文件 (*.*)"
        if mode == "batch":
            paths, _ = QFileDialog.getOpenFileNames(
                self, "选择多张静态图片", str(Path.home()), filter_text
            )
        else:
            path, _ = QFileDialog.getOpenFileName(
                self, "选择一张静态图片", str(Path.home()), filter_text
            )
            paths = [path] if path else []
        if paths:
            added = self.home.add_images(paths, mode)
            self.current_mode = self.home.active_mode()
            if self._category_page is not None:
                self._category_page.set_mode(self.current_mode)
            if mode == "batch" and (
                self._category_page is None or self.stack.currentWidget() is not self._category_page
            ):
                self._show_batch_page()
            if self.current_mode == "batch":
                self.statusBar().showMessage(
                    i18n.tr("已添加 {count} 张图片到批量列表。").format(count=added)
                )
            else:
                self.statusBar().showMessage(
                    i18n.tr("已选择 {count} 张图片。").format(count=1)
                )

    def paste_clipboard_images(self):
        clipboard = QApplication.clipboard()
        mime = clipboard.mimeData()
        paths = []
        if mime.hasUrls():
            paths = [u.toLocalFile() for u in mime.urls() if u.isLocalFile()]
        elif mime.hasImage():
            image = clipboard.image()
            if not image.isNull():
                folder = logs_dir().parent / "clipboard"
                folder.mkdir(parents=True, exist_ok=True)
                path = folder / f"paste-{__import__('time').strftime('%Y%m%d-%H%M%S')}.png"
                image.save(str(path), "PNG")
                paths = [str(path)]
        if paths:
            mode = self.home.active_mode()
            added = self.home.add_images(paths, mode)
            if self._category_page is not None:
                self._category_page.set_mode(mode)
            self.statusBar().showMessage(
                i18n.tr("粘贴添加 {count} 张图片。").format(count=added)
            )

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            mode = self.home.active_mode()
            self.home.add_images(paths, mode)
            if self._category_page is not None:
                self._category_page.set_mode(mode)
            event.acceptProposedAction()

    def open_category(self, category: str):
        self.queue.warmup.start()
        self.current_mode = self.home.active_mode()
        self.category_page.set_mode(self.current_mode)
        self.category_page.set_resolution_key(self.home.selected_resolution())
        self.category_page.set_category(category)
        self.stack.setCurrentWidget(self.category_page)

    def _back_to_home(self):
        if self._category_page is not None:
            self._category_page.stop_preview()
        self.stack.setCurrentWidget(self.home)

    def _on_page_changed(self, index: int):
        page = self.stack.widget(index)
        if page is self._history_page and self._history_page is not None:
            # 历史记录只在进入页面时读取，避免启动阶段额外解析 JSON 和填充表格。
            self._history_page.refresh()
            if i18n.language() != "zh":
                i18n.retranslate_tree(self._history_page)
        elif self._category_page is not None and page is not self._category_page:
            self._category_page.stop_preview()
        self._update_star_banner()

    def get_image_dimensions(self, image_path: str | Path) -> tuple[int, int] | None:
        """同一轮制作前复用尺寸结果，避免低清、比例和批量检查重复读图片头。"""
        path = Path(image_path)
        key = str(path.resolve())
        try:
            stat_result = path.stat()
            signature = (stat_result.st_mtime_ns, stat_result.st_size)
        except OSError:
            signature = None

        cached = self._image_dimension_cache.get(key)
        if cached is not None and signature is not None and cached[:2] == signature:
            return cached[2], cached[3]

        dimensions = read_image_dimensions(path)
        if dimensions is not None and signature is not None:
            width, height = dimensions
            self._image_dimension_cache[key] = (
                signature[0], signature[1], width, height
            )
        return dimensions

    def get_image_dimension_records(
        self,
        image_paths: list[str] | tuple[str, ...],
    ) -> list[tuple[str, int, int]]:
        records: list[tuple[str, int, int]] = []
        for raw_path in image_paths:
            dimensions = self.get_image_dimensions(raw_path)
            if dimensions is not None:
                width, height = dimensions
                records.append((str(raw_path), width, height))
        return records

    def _show_startup_overlay(self, stage: str):
        if self._startup_overlay is None:
            self._startup_overlay = StartupOverlay(self)
        self._startup_overlay.show_for(self, stage)

    def _hide_startup_overlay(self):
        if self._startup_overlay is not None:
            self._startup_overlay.hide()

    def _close_startup_overlay(self):
        if self._startup_overlay is not None:
            self._startup_overlay.close()
            self._startup_overlay = None

    def _clear_decision_buttons(self) -> None:
        while self.decision_buttons.count():
            item = self.decision_buttons.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        for shortcut in self._decision_shortcuts:
            shortcut.deleteLater()
        self._decision_shortcuts.clear()

    def _finish_inline_decision(self, value: object) -> None:
        self._decision_result = value
        if self._decision_loop is not None and self._decision_loop.isRunning():
            self._decision_loop.quit()

    def _inline_ask(
        self,
        message: str,
        choices: list[tuple[str, object, str]],
        *,
        default: object = None,
        title: str | None = None,
    ) -> object:
        """在主窗口顶部显示内联选择条；不创建 QMessageBox 或独立窗口。"""
        self._hide_startup_overlay()
        translated_message = i18n.tr(message).replace("\n", "<br>")
        if title:
            translated_message = f"<b>{i18n.tr(title)}</b><br><br>{translated_message}"
        self.decision_label.setText(translated_message)
        self._clear_decision_buttons()

        default_button: QPushButton | None = None
        cancel_value: object = None
        has_cancel = False
        for label, value, object_name in choices:
            button = QPushButton(i18n.tr(label))
            button.setObjectName(object_name or "InlineDecisionButton")
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(
                lambda _checked=False, chosen=value: self._finish_inline_decision(chosen)
            )
            self.decision_buttons.addWidget(button)
            if value == default:
                default_button = button
            if value is None:
                cancel_value = value
                has_cancel = True

        if default_button is None and self.decision_buttons.count():
            default_button = self.decision_buttons.itemAt(0).widget()

        loop = QEventLoop(self)
        self._decision_loop = loop
        self._decision_result = None

        self.decision_bar.show()
        self.decision_bar.raise_()
        QApplication.processEvents()

        if default_button is not None:
            enter_shortcut = QShortcut(QKeySequence("Return"), self.decision_bar)
            enter_shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            enter_shortcut.activated.connect(default_button.click)
            self._decision_shortcuts.append(enter_shortcut)
        if has_cancel:
            escape_shortcut = QShortcut(QKeySequence("Escape"), self.decision_bar)
            escape_shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            escape_shortcut.activated.connect(
                lambda: self._finish_inline_decision(cancel_value)
            )
            self._decision_shortcuts.append(escape_shortcut)

        loop.exec()
        self._decision_loop = None
        self.decision_bar.hide()
        self._clear_decision_buttons()
        return self._decision_result

    def _confirm_low_resolution_images(
        self,
        images: list[str],
        records: list[tuple[str, int, int]] | None = None,
    ) -> bool:
        if records is None:
            records = self.get_image_dimension_records(images)
        low_resolution = [
            (path, width, height)
            for path, width, height in records
            if width < LOW_RESOLUTION_LIMIT or height < LOW_RESOLUTION_LIMIT
        ]
        if not low_resolution:
            return True

        self.raise_()
        self.activateWindow()
        QApplication.processEvents()
        message = (
            "检查到图片分辨率不足 720p，视频效果有限。\n是否还需要进行任务？"
        )
        details = format_low_resolution_details(low_resolution)
        if details:
            message = f"{message}\n\n{details}"

        choice = self._inline_ask(
            message,
            [
                ("继续制作", True, "InlineDecisionPrimary"),
                ("更换图片", False, "InlineDecisionButton"),
            ],
            default=False,
            title="图片分辨率较低",
        )
        accepted = choice is True
        if accepted:
            self._show_startup_overlay("正在检查图片比例…")
        return accepted

    def _confirm_batch_canvas_ratio(
        self,
        images: list[str],
        current_resolution: str,
        records: list[tuple[str, int, int]] | None = None,
    ) -> str | None:
        """批量任务共用一个输出比例；含 4:3 图片时先汇总并让用户统一选择。"""
        if len(images) <= 1:
            return current_resolution

        if records is None:
            records = self.get_image_dimension_records(images)
        counts = count_canvas_ratios(records)
        four_three_count = counts[CANVAS_RATIO_4_3]
        if four_three_count <= 0:
            return current_resolution

        sixteen_nine_count = counts[CANVAS_RATIO_16_9]
        other_count = counts.get("other", 0)
        current_is_four_three = str(current_resolution).endswith("_4x3")
        mixed = sixteen_nine_count + other_count > 0
        if not mixed and current_is_four_three:
            return current_resolution

        non_four_three_count = sixteen_nine_count + other_count
        recommend_four_three = four_three_count > non_four_three_count
        if four_three_count == non_four_three_count:
            recommend_four_three = current_is_four_three

        message = i18n.tr(
            "本批图片检测到不同比例，批量任务需要统一输出比例。\n\n"
            "4:3 图片：{four} 张\n"
            "16:9 或其他横图：{other} 张\n\n"
            "请选择本批统一按哪种比例制作；未选中比例的图片会居中裁切到对应画布，"
            "特效也会按该画幅重新排布。"
        ).format(four=four_three_count, other=non_four_three_count)
        if other_count:
            message += "\n" + i18n.tr(
                "其中 {count} 张为其他比例，后续还会单独提示裁切方式。"
            ).format(count=other_count)

        recommended_ratio = (
            CANVAS_RATIO_4_3 if recommend_four_three else CANVAS_RATIO_16_9
        )
        choice = self._inline_ask(
            message,
            [
                ("统一 16:9", CANVAS_RATIO_16_9, "InlineDecisionButton"),
                ("统一 4:3", CANVAS_RATIO_4_3, "InlineDecisionPrimary"),
                ("取消", None, "InlineDecisionButton"),
            ],
            default=recommended_ratio,
            title="批量任务选择统一比例",
        )
        if choice is None:
            return None
        target_ratio = choice
        base_resolution = "1080p" if str(current_resolution).startswith("1080p") else "720p"
        target_resolution = (
            f"{base_resolution}_4x3" if target_ratio == CANVAS_RATIO_4_3 else base_resolution
        )
        self.home.set_resolution(target_resolution)
        self._show_startup_overlay("正在检查图片比例…")
        return self.home.selected_resolution()

    def _confirm_aspect_ratio_images(
        self,
        images: list[str],
        ratio_label: str = "16:9",
        records: list[tuple[str, int, int]] | None = None,
    ) -> str | None:
        if records is None:
            records = self.get_image_dimension_records(images)
        mismatch = [
            (path, width, height)
            for path, width, height in records
            if not is_safe_landscape_aspect(width, height)
        ]
        if not mismatch:
            return FIT_COVER

        details = format_aspect_details(mismatch)
        message = i18n.tr(
            "检测到以下图片比例非常规。\n\n"
            "v0.5 暂不支持竖版、方形成品，当前仅支持 16:9 与 4:3 横版输出。"
            "选择“按推荐继续”后，会先将图片居中裁剪到 {ratio} 特效画布，"
            "特效也会按该画幅重新排布并铺满画面；"
            "竖屏、方形或其他非常规比例都按居中裁切处理，可能裁掉较多主体。\n\n"
            "选择“更换图片”将取消本次制作，你可以换用常规横图后重新开始。\n\n"
            "以下图片："
        ).format(ratio=ratio_label)
        if details:
            message = f"{message}\n{details}"

        choice = self._inline_ask(
            message,
            [
                ("按推荐继续", FIT_COVER, "InlineDecisionPrimary"),
                ("更换图片", None, "InlineDecisionButton"),
            ],
            default=FIT_COVER,
            title="图片比例非常规，是否更换？",
        )
        if choice == FIT_COVER:
            self._show_startup_overlay("正在创建制作任务…")
            return FIT_COVER
        return None

    def enqueue_effect(self, effect: dict):
        if self._enqueue_in_progress:
            return

        images = self.home.image_paths()
        if not images:
            self.choose_images(self.current_mode)
            images = self.home.image_paths()
        if not images:
            return

        self._enqueue_in_progress = True
        self._show_startup_overlay("正在检查图片尺寸与画幅…")
        try:
            # 一次读取并缓存，低清、批量比例和非常规比例检查共用同一份结果。
            dimension_records = self.get_image_dimension_records(images)

            if not self._confirm_low_resolution_images(images, dimension_records):
                self._back_to_home()
                self.statusBar().showMessage(
                    i18n.tr("已取消制作，请更换为更清晰的图片。"),
                    8000,
                )
                return

            resolution = self.home.selected_resolution()
            resolution = self._confirm_batch_canvas_ratio(
                images,
                resolution,
                records=dimension_records,
            )
            if resolution is None:
                self._back_to_home()
                self.statusBar().showMessage(
                    i18n.tr("已取消批量制作，请重新选择统一的输出比例。"),
                    8000,
                )
                return

            resolution_spec = RESOLUTIONS[resolution]
            canvas_ratio_label = str(resolution_spec.get("aspect_ratio") or "16:9")
            fit_mode = self._confirm_aspect_ratio_images(
                images,
                canvas_ratio_label,
                records=dimension_records,
            )
            if fit_mode is None:
                self._back_to_home()
                self.statusBar().showMessage(
                    i18n.tr("已取消制作，请更换为常规横图后再试。"),
                    8000,
                )
                return

            mode = self.home.active_mode()
            if len(images) > 1:
                mode = "batch"
            elif mode == "batch":
                mode = "single"
            self.current_mode = mode
            if self._category_page is not None:
                self._category_page.set_mode(mode)

            self._show_startup_overlay("正在检查输出目录并创建制作任务…")
            output_dir = self.home.output_dir_text()
            if not output_dir:
                output_dir = str(default_output_dir())
                self.home.set_output_dir(output_dir)

            output_path = Path(output_dir)
            probe = output_path / ".wallpaper-studio-write-test"
            try:
                output_path.mkdir(parents=True, exist_ok=True)
                probe.write_text("ok", encoding="utf-8")
            except Exception:
                self.statusBar().showMessage(
                    "输出目录不可用，请更换为本机可访问的文件夹后再制作。",
                    8000,
                )
                self.home.focus_output()
                return
            try:
                probe.unlink(missing_ok=True)
            except OSError:
                pass

            self.settings.update({
                "output_dir": output_dir,
                "resolution": resolution,
            })
            save_settings(self.settings)
            self._show_startup_overlay("正在启动编码并打开制作队列…")
            self.queue.enqueue(images, effect, resolution, output_dir,
                               bool(self.settings.get("keep_temp_on_success", False)), mode=mode,
                               fit_mode=fit_mode)
            self._show_queue_page()
            resolution_text = resolution_label(resolution)
            effect_label = i18n.tr_effect_short_name(effect["id"], effect["name"])
            if mode == "batch":
                self.statusBar().showMessage(f"已加入 {len(images)} 个批量任务：{effect_label} / {resolution_text}")
            else:
                self.statusBar().showMessage(f"已加入制作队列：{effect_label} / {resolution_text}")
        finally:
            self._enqueue_in_progress = False
            self._close_startup_overlay()

    def _queue_changed(self):
        # QueuePage 构造时已连接 queue_changed 并自行 refresh；这里只更新主窗口状态，
        # 避免同一进度事件让队列页连续刷新两次。
        self._update_star_banner()
        active = next((i for i in self.queue.items if i["status"] == "制作中"), None)
        if active:
            self.statusBar().showMessage(self._queue_status_text(active))

    def _queue_status_text(self, item: dict) -> str:
        effect_data = item.get("effect") or {}
        effect_name = i18n.tr_effect_short_name(
            effect_data.get("id", ""), effect_data.get("name", "")
        )
        stage = i18n.tr(str(item.get("stage") or ""))
        timing = QueuePage._timing_text(item)
        suffix = f" · {timing}" if timing else ""
        percent_text = "…" if item.get("busy") else f"{int(item.get('percent', 0))}%"
        if i18n.language() == "en":
            return f"{effect_name}: {stage} ({percent_text}){suffix}"
        return f"{effect_name}：{stage}（{percent_text}）{suffix}"

    def _task_progress(self, job_id: str, percent: int, stage: str):
        item = next((candidate for candidate in self.queue.items if candidate.get("job_id") == job_id), None)
        if item:
            self.statusBar().showMessage(self._queue_status_text(item))
        elif i18n.language() == "en":
            self.statusBar().showMessage(f"Rendering {percent}%: {i18n.tr(stage)}")
        else:
            self.statusBar().showMessage(f"制作中 {percent}%：{stage}")

    def _task_succeeded(self, job_id: str, result: dict):
        if self._history_page is not None:
            self._history_page.refresh()
        self.statusBar().showMessage(f"完成：{result.get('effect_name', '')} → {result.get('folder', '')}")

    def _task_failed(self, job_id: str, error: str):
        # 批量制作时不弹模态框打断；失败原因已写入队列行和任务日志。
        self.statusBar().showMessage("有任务未完成，可在制作队列中查看原因并重试。", 8000)

    def _all_finished(self):
        if self._history_page is not None:
            self._history_page.refresh()
        self.statusBar().showMessage("队列全部结束。")

    def open_folder(self, path: str, create_missing: bool = False):
        if not path:
            return
        try:
            target = Path(path)
            if target.is_file():
                target = target.parent
            if not target.exists():
                if not create_missing:
                    self.statusBar().showMessage(
                        "文件夹不存在，可能任务尚未完成或已被移动。", 6000
                    )
                    return
                target.mkdir(parents=True, exist_ok=True)
            if not target.is_dir():
                raise NotADirectoryError(str(target))
            opened = QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))
            if not opened:
                raise OSError("系统拒绝打开该文件夹。")
        except Exception:
            self.statusBar().showMessage(
                "文件夹打开失败，请检查路径或手动打开资源管理器。", 7000
            )

    def export_diagnostics(self):
        default_name = f"WallpaperMotion-diagnostics-{__import__('time').strftime('%Y%m%d-%H%M%S')}.zip"
        dest, _ = QFileDialog.getSaveFileName(
            self,
            "导出诊断包",
            str(Path.home() / "Desktop" / default_name),
            "诊断包 (*.zip)",
        )
        if not dest:
            return
        try:
            bundle = export_diagnostic_bundle(dest)
        except Exception:
            self.statusBar().showMessage("诊断包导出失败，请查看日志目录。", 7000)
            return
        choice = self._inline_ask(
            "诊断包已保存，包含版本信息、设置、历史和最近日志，可在反馈问题时发送。",
            [
                ("打开文件夹", True, "InlineDecisionPrimary"),
                ("知道了", False, "InlineDecisionButton"),
            ],
            default=False,
            title="诊断包已生成",
        )
        if choice is True:
            self.open_folder(str(bundle.parent), create_missing=True)

    def send_email(self):
        QDesktopServices.openUrl(QUrl(
            f"mailto:{EMAIL}?subject=Pic-Motion%20%E5%8F%8D%E9%A6%88&body="
        ))

    def show_usage(self):
        self._inline_ask(
            f"""<b>图片动效 pic-motion v{VERSION}</b><br>
图片动效化与视频壁纸生成工具 · 让相册壁纸活跃起来<br><br>
1. 首页默认是“单文件制作”：选择、拖入或 Ctrl+V 粘贴一张静态图片。<br>
2. 点击首页“进入批量制作”，可在批量界面添加多张图片；多张图片会使用同一个效果并按队列顺序制作。<br>
3. 选择输出清晰度（1080p 或 720p）和画幅比例（16:9 或 4:3）；4:3 会按 4:3 画布重新排布特效并铺满画面，图片居中裁切，不做模糊补边。<br>
4. 进入效果分类，在旁边预览效果；单文件点击“开始制作”，批量点击“加入批量制作队列”。<br>
5. 队列会顺序制作；可暂停后续任务、移除等待项、重试失败项，或取消当前任务。<br>
6. 完成后可直接打开独立成品文件夹，文件夹内只保留最终视频；报告、封面和日志会归档到本机历史记录目录。v0.5 暂不支持竖版、方形成品，当前仅支持 16:9 与 4:3 横版输出；常见横屏比例会自动居中裁切适配，竖屏、方形或其他非常规比例会先在顶部提示是否更换，选择继续将居中裁剪到所选画幅画布，4:3 特效也会按 4:3 画布重新排布并铺满画面。<br>
7. 制作速度会受图片复杂度和电脑性能影响，请耐心等待。<br><br>
<b>反馈与更新：</b>帮助菜单可导出诊断包、在“反馈与链接”中提交 Bug 或功能建议、查看日志和历史记录、检查更新或发送邮件。
""",
            [("知道了", True, "InlineDecisionPrimary")],
            default=True,
            title="使用说明",
        )

    def show_about(self):
        self._inline_ask(
            f"""<b>图片动效 pic-motion</b><br>
图片动效化与视频壁纸生成工具 · 让相册壁纸活跃起来<br>
版本：v{VERSION}<br>
作者：<a href="{AUTHOR}">{AUTHOR}</a><br>
反馈邮箱：{EMAIL}<br>
GitHub 仓库：测试完善后公开<br><br>
内置多款已确认动态壁纸效果，覆盖多个分类；支持批量队列、预览、制作报告、历史记录和日志目录。<br>
本地渲染，不上传图片。
""",
            [("知道了", True, "InlineDecisionPrimary")],
            default=True,
            title="关于",
        )

    def check_update(self):
        if self.update_checker and self.update_checker.isRunning():
            return
        # 更新检查只在用户点击菜单时需要；延迟导入可避免启动路径加载 urllib/ssl/http 栈。
        from .updater import UpdateChecker

        self.statusBar().showMessage("正在检查 GitHub 更新…")
        self.update_checker = UpdateChecker()
        self.update_checker.checked.connect(self._update_checked)
        self.update_checker.failed.connect(self._update_failed)
        self.update_checker.start()

    def _update_checked(self, data: dict):
        self.statusBar().showMessage("更新检查完成。")
        current = tuple(int(x) for x in VERSION.split(".") if x.isdigit())
        latest_raw = data.get("latest", "0.0.0")
        try:
            latest = tuple(int(x) for x in latest_raw.split(".") if x.isdigit())
        except Exception:
            latest = current
        if latest > current:
            choice = self._inline_ask(
                f"当前版本 v{VERSION}，最新版本 v{latest_raw}。\n是否打开 GitHub Release 下载页？",
                [
                    ("打开下载页", True, "InlineDecisionPrimary"),
                    ("稍后", False, "InlineDecisionButton"),
                ],
                default=False,
                title="发现新版本",
            )
            if choice is True:
                open_url(data.get("url") or RELEASES_URL)
        else:
            self.statusBar().showMessage(f"当前已是最新版本 v{VERSION}。", 6000)

    def _update_failed(self, error: str):
        self.statusBar().showMessage("更新检查失败。", 6000)
        choice = self._inline_ask(
            "暂时无法访问 GitHub 更新接口，可稍后重试，或手动打开 Releases 页面。",
            [
                ("打开 Releases", True, "InlineDecisionPrimary"),
                ("知道了", False, "InlineDecisionButton"),
            ],
            default=False,
            title="检查更新",
        )
        if choice is True:
            open_url(RELEASES_URL)

    def closeEvent(self, event):
        has_active_tasks = any(
            item["status"] in {"等待中", "制作中"} for item in self.queue.items
        )
        if has_active_tasks and not self._force_close:
            choice = self._inline_ask(
                "队列中还有等待或正在制作的任务。退出会停止当前制作并清空本次队列，"
                "已生成的成品不会删除。",
                [
                    ("继续制作", False, "InlineDecisionPrimary"),
                    ("退出并停止", True, "InlineDecisionButton"),
                ],
                default=False,
                title="确认退出",
            )
            if choice is not True:
                event.ignore()
                return
            self._force_close = True
            self.queue.cancel_current()
            if self.queue.current is not None:
                self.queue.current.wait(10000)
        if self._category_page is not None:
            self._category_page.stop_preview()
        font_coverage_timer = getattr(self, "_font_coverage_timer", None)
        if font_coverage_timer is not None:
            font_coverage_timer.stop()
        if self.update_checker and self.update_checker.isRunning():
            self.update_checker.wait(1000)
        event.accept()


def main(splash=None) -> int:
    configure_windows_app_user_model_id()
    i18n.install_i18n()
    initial_settings = load_settings()
    i18n.set_language(initial_settings.get("language", "zh"))
    app = QApplication(sys.argv)
    app.setApplicationName("Pic-Motion")
    app.setApplicationVersion(VERSION)
    app.setWindowIcon(load_application_icon())
    app.setStyle("Fusion")
    configure_application_font(app, initial_settings)
    install_crash_logging()
    window = MainWindow(initial_settings)
    window.show()
    app.processEvents()
    if splash is not None:
        splash.close()
    window.raise_()
    window.activateWindow()
    bring_window_to_front(int(window.winId()))
    app.processEvents()
    return app.exec()
