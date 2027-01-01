# -*- coding: utf-8 -*-
"""轻量中英文界面层。

当前迭代只做源码级快速切换：默认中文，切换到英文后由 Qt 文本 setter 自动翻译。
内部任务状态、效果 id、文件路径和渲染日志不翻译，避免影响队列与制作链路。
"""
from __future__ import annotations

import ctypes
import json
import os
import re
import weakref
from typing import Any, Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QGroupBox, QLabel, QLineEdit,
    QListWidgetItem, QMenu, QMenuBar, QMessageBox, QProgressBar, QPushButton,
    QRadioButton, QStatusBar, QTableWidget, QTableWidgetItem, QToolTip, QWidget,
)

from .catalog import AUTHOR, CATEGORIES, EFFECTS, EMAIL, REPO_URL, VERSION

LANG = "zh"
_INSTALLED = False
_RESTORING = False
_ITEM_SOURCES: "weakref.WeakKeyDictionary[Any, str]" = weakref.WeakKeyDictionary()
_ITEM_TOOLTIP_SOURCES: "weakref.WeakKeyDictionary[Any, str]" = weakref.WeakKeyDictionary()
_SOURCE_ROLE = Qt.UserRole + 100
_TOOLTIP_SOURCE_ROLE = Qt.UserRole + 101
_SKIP_ROLE = Qt.UserRole + 102
_SKIP_TOOLTIP_ROLE = Qt.UserRole + 103

# 繁体模式优先使用 Windows 本地字符转换，避免为了界面文案额外引入 OpenCC 依赖。
# 词组表只修正单字转换无法判断的常用界面词；其余字形交给系统 LCMapStringEx。
_TRADITIONAL_PHRASES = {
    "软件": "軟體",
    "界面": "介面",
    "视频": "影片",
    "分辨率": "解析度",
    "文件夹": "資料夾",
    "队列": "佇列",
    "制作": "製作",
    "默认": "預設",
    "搜索": "搜尋",
    "设置": "設定",
    "保存": "儲存",
    "打开": "開啟",
}
_TRADITIONAL_CACHE: dict[str, str] = {}


def _windows_to_traditional(text: str) -> str:
    if os.name != "nt" or not text:
        return text
    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.LCMapStringEx.argtypes = [
            ctypes.c_wchar_p,
            ctypes.c_uint32,
            ctypes.c_wchar_p,
            ctypes.c_int,
            ctypes.c_wchar_p,
            ctypes.c_int,
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_void_p,
        ]
        kernel32.LCMapStringEx.restype = ctypes.c_int
        buffer = ctypes.create_unicode_buffer(len(text) + 1)
        # LCMAP_TRADITIONAL_CHINESE
        length = kernel32.LCMapStringEx(
            "zh-CN", 0x04000000, text, len(text), buffer, len(buffer), None, None, 0
        )
        if length > 0:
            return buffer.value
    except Exception:
        pass
    return text


def to_traditional_chinese(text: Any) -> str:
    value = str(text or "")
    if not value or not _is_chinese(value):
        return value
    cached = _TRADITIONAL_CACHE.get(value)
    if cached is not None:
        return cached

    converted = value
    for simplified, traditional in sorted(
        _TRADITIONAL_PHRASES.items(), key=lambda item: len(item[0]), reverse=True
    ):
        converted = converted.replace(simplified, traditional)
    converted = _windows_to_traditional(converted)
    # 系统 API 会保留“制作”的“制”；词组表已先替换，这里兜底动态拼接文本。
    converted = converted.replace("制作", "製作")
    _TRADITIONAL_CACHE[value] = converted
    return converted


_STATUS_ZH = {
    "success": "成功",
    "completed": "完成",
    "failed": "失败",
    "running": "制作中",
    "pending": "等待中",
    "waiting": "等待中",
    "canceled": "已取消",
    "cancelled": "已取消",
}

_CATEGORY_EN = {
    "块状吸附还原": "Block Assembly & Restore",
    "粒子弧线与花瓣碎片": "Particles, Arcs & Petals",
    "人物微动与视差漂移": "Portrait Motion & Parallax",
    "波浪流体与轻故障": "Waves, Fluid & Glitch",
    "柔光雾霭散景": "Soft Mist & Bokeh",
    "多效串联综合融合": "Multi-Effect Fusion",
    "推荐特效": "Recommended Effects",
}

_CATEGORY_SHORT_ZH = {
    "块状吸附还原": "块状吸附",
    "粒子弧线与花瓣碎片": "粒子与花瓣",
    "人物微动与视差漂移": "微动与漂移",
    "波浪流体与轻故障": "波浪流体",
    "柔光雾霭散景": "柔雾散景",
    "多效串联综合融合": "多效串联融合",
    "推荐特效": "推荐特效",
}

_CATEGORY_SHORT_EN = {
    "块状吸附还原": "Block\nAssembly",
    "粒子弧线与花瓣碎片": "Particles\nand Petals",
    "人物微动与视差漂移": "Portrait\nand Parallax",
    "波浪流体与轻故障": "Waves\nand Glitch",
    "柔光雾霭散景": "Soft\nBokeh",
    "多效串联综合融合": "Multi-Effect\nFusion",
    "推荐特效": "Recommended",
}

_EFFECT_EN = {
    # 已下线效果仅保留历史队列/记录的英文显示，不再进入当前 catalog。
    "块状吸附强化A": "Block Strengthened A",
    "块状逐级吸附还原版": "Stepwise Block Restore",
    "轨道光粒环绕汇聚版": "Orbit Glow Assembly",
    "自然还原块状汇聚版": "Natural Restore Block Flow",
    "弧线落地还原版": "Arc Landing Restore",
    "弧形像素汇聚版": "Arc Pixel Assembly",
    "径向碎片扩散回收版": "Radial Shatter & Restore",
    "块状流体花瓣-八秒慢版": "Block Fluid Petal · 8s Slow",
    "慢散快收周期B": "Slow Disperse, Fast Restore B",
    "三层视差景深漂移版": "Three-Layer Parallax Depth Drift",
    "透明融合视差柔光-六秒版": "Transparent Parallax Soft Light · 6s",
    "流体波纹色散版": "Fluid Wave Chromatic Dispersion",
    "微风故障流体-八秒慢版": "Breeze Glitch Fluid · 8s Slow",
    "暖雾轮廓散景上浮-八秒版": "Warm Mist Rim Bokeh Rise · 8s",
    "星河流萤极光-八秒版": "Galaxy Firefly Aurora · 8s",
    "柔雾散景低幅柔光-八秒版": "Soft Mist Bokeh Low Motion · 8s",
    "琉璃水镜涟漪-八秒版": "Glass Water Mirror Ripple · 8s",
    "霓虹流光散景-八秒版": "Neon Light Bokeh · 8s",
    "轨道块影环绕扫光-八秒版": "Orbit Block Shadow Sweep · 8s",
    "镜像块状游丝环绕扫光-十六秒版": "Mirror Block Wisp Sweep · 16s",
    "块面拖尾游丝光尾-八秒版": "Block Trail Wisp Light Tail · 8s",
    "三效合并幅度三版": "Combined Grand Three-Effect",
    "AB块状光粒顺序串联版": "AB Block Particle Sequential Chain",
    "人物微动加强三版": "Enhanced Portrait Motion 3",
    "晨光金瓣花瓣-八秒版": "Morning Golden Petals · 8s",
    "游丝弧带层次扫光-八秒版": "Wisp Arc Ribbon Layered Sweep · 8s",
}

# 芯片和队列紧凑列使用短名；时长由独立标签显示，完整 catalog 名称保留在目录数据、历史记录和搜索中。
_EFFECT_SHORT_ZH = {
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

_EFFECT_SHORT_EN = {
    "assemble-full-restore": "Step Restore",
    "orbit-glow-assemble": "Orbit Glow Gather",
    "natural-restore-a": "Natural Block Flow",
    "natural-arc-landing-c": "Arc Landing",
    "arc-pixel-assemble": "Pixel Arc Gather",
    "radial-shatter-2x": "Radial Shard Return",
    "block-fluid-petal-8s": "Block Fluid Petal",
    "slow-drift-fast-back-b": "Slow Drift B",
    "parallax-depth-c": "Parallax Drift",
    "smooth-light-soft": "Soft Light Parallax",
    "fluid-waves-dispersion": "Fluid Wave Dispersion",
    "breeze-glitch-fluid-8s": "Breeze Glitch",
    "rim-flake-bokeh-rise": "Rim Bokeh Rise",
    "mist-galaxy-02": "Galaxy Firefly",
    "bokeh-soft-mist-60": "Soft Mist Bokeh",
    "mist-water-04": "Glass Water Ripple",
    "mist-neon-05": "Neon Bokeh",
    "orbit-block-sweep-60": "Orbit Ring Sweep",
    "mirror-block-wisp-16s": "Wisp Orbit Sweep",
    "wisp-block-tail-60": "Trail Wisp Tail",
    "combined-grand": "Grand Mix",
    "ab-sequential-chain": "AB Block Particles",
    "head-wave-motion": "Motion Plus 3",
    "mist-dawn-03": "Golden Petals",
    "wisp-arc-ribbon-60": "Wisp Arc Sweep",
}

_DESCRIPTION_EN = {
    "保留原始块状汇聚的力量感，完整人物先出现，再散开、吸附回流，首尾清晰还原。": "Keeps the powerful block assembly: the full portrait appears first, then breaks apart and reassembles with a clear restore at both ends.",
    "块面逐级错位、弧线回收，结尾完整回到原图，节奏更稳。": "Blocks shift in stages and return along arcs, ending on the complete original image with a steadier rhythm.",
    "块状归位时加入轨道光粒环绕，汇聚过程更有层次。": "Orbiting light particles surround the blocks as they settle, adding depth to the assembly.",
    "块状散开后自然回收，末段用清晰原图交叉淡化，避免突然跳回。": "Blocks disperse and return naturally, with a clean crossfade to the original near the end to avoid a sudden jump.",
    "保留弧线位移和轻微残影，弧线与残影同步归零后清晰落地。": "Keeps arc motion and subtle trails; the arcs and trails settle together for a clean landing.",
    "像素色块沿弧线飞散、汇聚，形成颗粒感更强的重组过程。": "Pixel blocks fly along arcs and gather into a more textured reconstruction.",
    "中心径向碎片扩散后快速回收，采用已确认的 2 倍速五秒节奏。": "Radial shards expand from the center and quickly return in the approved five-second 2x rhythm.",
    "块状、流体与花瓣三类动作在八秒内依次衔接，节奏放慢、过渡柔和。": "Block, fluid and petal motions connect over eight seconds with a slower, softer transition.",
    "缓慢景深漂流外散，随后快速风向回收，提前恢复清晰画面。": "A slow depth drift moves outward, then a fast wind-like return restores clarity early.",
    "前中后三层轻微视差漂移，配合柔和粒子，适合人物和主体图片。": "Subtle foreground, middle and background parallax with soft particles, ideal for portraits and main subjects.",
    "透明图层融合、轻微视差与柔光扫过，动作克制，不做夸张变形。": "Transparent layers, gentle parallax and a soft light sweep with restrained motion and no exaggerated distortion.",
    "流体波纹推动画面，边缘加入轻微色散，主体区域保持稳定。": "Fluid waves move the image while subtle edge chromatic dispersion keeps the main subject stable.",
    "微风、轻故障、流体、花瓣与镜像分段融合，八秒慢版，故障幅度克制。": "Breeze, light glitch, fluid, petals and mirror segments blend in an eight-second slow version with restrained glitch effects.",
    "暖色轮廓光、雾霭和上浮散景，末段缓慢消散，不硬切回原图。": "Warm rim light, mist and rising bokeh slowly dissipate at the end without a hard cut back.",
    "星河、流萤与极光色雾融合，低频柔光运动，适合夜间和人物壁纸。": "Galaxy, fireflies and aurora-colored mist blend in slow soft-light motion, suitable for night and portrait wallpapers.",
    "低幅度柔雾与散景同深漂移，运动更顺滑。": "Low-amplitude mist and bokeh drift together in depth for smoother motion.",
    "琉璃质感水镜、涟漪和月光反射，柔光缓慢流动。": "Glass-like water mirror, ripples and moonlight reflections flow slowly in soft light.",
    "霓虹色流光与散景翅膀光效，边缘光感更强但主体保持清晰。": "Neon light trails and bokeh wing effects strengthen edge light while keeping the subject clear.",
    "轨道块影环绕与层次扫光同步运动，连贯且有速度感。": "Orbiting block shadows and layered light sweeps move together with continuous speed.",
    "镜像、块状、游丝、轨道和扫光五段融合，十六秒完整串联。": "Mirror, blocks, wisps, orbit and sweep connect in five stages over sixteen seconds.",
    "块面拖尾与游丝光尾同向运动，轨迹更连续。": "Block trails and wisp light tails move in the same direction for a continuous path.",
    "波浪、色散、雾光、粒子和扫光的大幅度合并版本，视觉层次最丰富。": "A large-scale fusion of waves, dispersion, mist light, particles and sweeps with the richest visual layers.",
    "A 块状消散归位结束后，B 光粒与块状效果再接续，不是简单拼接。": "After A finishes its block dispersion and restore, B continues with particles and blocks rather than a simple cut.",
    "头部与身体低幅 wave、背景流体和轻微色散，人物主体保持可见。": "Low-amplitude head and body wave, background fluid motion and subtle dispersion keep the portrait visible.",
    "晨光、金色花瓣与暖色雾霭融合，氛围明亮柔和。": "Morning light, golden petals and warm mist blend into a bright, gentle atmosphere.",
    "弧带游丝分层运动，配合扫光和块面，顺滑呈现。": "Layered arc ribbons and wisps move with light sweeps and blocks for a smooth presentation.",
}

TRANSLATIONS: dict[str, str] = {
    # Common / window
    "图片动效": "Pic-Motion",
    "图片动效 pic-motion": "Pic-Motion",
    "壁纸动效": "Wallpaper Motion",
    "就绪：先选择图片，再进入分类选择效果。": "Ready: choose an image first, then open a category and pick an effect.",
    "已整理旧成品目录：成品文件夹只保留视频，辅助文件已归档到历史记录目录。": "Legacy output folders were organized: only videos remain in output folders; supporting files were archived to the history folder.",

    # Preview
    "效果预览界面": "Effect Preview",
    "选择左侧效果后在此预览": "Select an effect on the left to preview it here",
    "暂停预览": "Pause",
    "继续播放": "Resume",
    "播放预览": "Play",
    "预览不可用": "Preview unavailable",
    "预览会自动循环播放；点击可暂停或继续。": "The preview loops automatically. Click to pause or resume.",
    "正在准备预览…": "Preparing preview…",
    "预览文件缺失；仍可正常制作。": "Preview file is missing; rendering still works normally.",
    "预览暂时无法播放，制作功能不受影响。": "The preview cannot play right now, but rendering is unaffected.",

    # Home
    "让相册壁纸活跃起来": "Make Album Wallpapers Come Alive",
    "让你的壁纸动起来": "Bring Your Wallpapers to Life",
    "图片动效化与视频壁纸生成工具｜先选择一张图片，再挑选效果并预览；多张图片可进入批量制作。": "Image motion and video wallpaper maker｜Choose one image, then pick an effect and preview it. Use batch mode for multiple images.",
    "先选择一张图片，再挑选效果并预览；多张图片可进入批量制作。": "Choose one image, then pick an effect and preview it. Use batch mode for multiple images.",
    "输出目录": "Output folder",
    "选择成片保存目录": "Choose where finished videos are saved",
    "尚未选择输出目录": "No output folder selected",
    "手动输入输出目录": "Enter the output folder manually",
    "点击“浏览”选择成片保存目录": "Click Browse to choose where finished videos are saved",
    "编辑": "Edit",
    "浏览": "Browse",
    "分辨率": "Resolution",
    "比例": "Ratio",
    "单文件制作": "Single file",
    "主要界面": "Main workflow",
    "一张图片 → 预览效果 → 开始制作": "One image → preview effect → start rendering",
    "点击选择一张图片\n也可以拖入窗口或 Ctrl+V 粘贴": "Click to choose one image\nYou can also drag it in or press Ctrl+V",
    "尚未选择图片": "No image selected",
    "选择图片": "Choose image",
    "返回首页并打开图片选择窗口": "Return home and open the image picker",
    "（建议图片 16:9）": "(16:9 recommended)",
    "选择效果": "Effects",
    "移除图片": "Remove image",
    "下一步：选择效果分类": "Next: choose an effect category",
    "批量制作": "Batch mode",
    "附属功能": "Optional",
    "批量队列\n多图逐张制作": "Batch queue\nRender multiple images",
    "进入批量制作": "Open batch mode",
    "多张图片共用一个效果，按队列逐张制作；点击进入批量界面。": "Multiple images share one effect and render one by one. Open the batch page to manage them.",
    "添加多张图片后，选择同一个效果，队列会逐张制作；可暂停、重试、取消或移除。": "After adding images, choose one shared effect. The queue renders them one by one; you can pause, retry, cancel or remove tasks.",
    "添加多张图片": "Add images",
    "移除选中": "Remove selected",
    "清空列表": "Clear list",
    "选择效果分类": "Choose an effect category",
    "点击分类查看效果预览": "Click a category to preview effects",
    "选择输出目录": "Select output folder",
    "图片无法读取，请重新选择": "The image cannot be read. Please choose another file.",
    "选择一张静态图片": "Select one still image",
    "选择多张静态图片": "Select multiple still images",
    "已选择 1 张图片。": "1 image selected.",
    "已选择 {count} 张图片。": "{count} image(s) selected.",
    "已添加 {count} 张图片到批量列表。": "Added {count} image(s) to the batch list.",
    "粘贴添加 {count} 张图片。": "Pasted and added {count} image(s).",
    "已选择图片": "Image selected",
    "已添加 {count} 张图片": "{count} images added",
    "更换图片": "Change image",
    "图片文件 (*.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff *.avif);;所有文件 (*.*)": "Image files (*.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff *.avif);;All files (*.*)",

    # Tools menu and Windows slideshow
    "工具": "Tools",
    "字体": "Font",
    "默认字体": "Default font",
    "自动推荐": "Auto recommended",
    "抖音美好体": "Douyin Sans",
    "阿里巴巴普惠体 3.0": "Alibaba PuHuiTi 3.0",
    "思源黑体 SC": "Source Han Sans SC",
    "颜体楷书繁体": "Yan Kai TC",
    "顏體楷書繁體": "Yan Kai TC",
    "长城彩云体繁": "Great Wall CaiYun TC",
    "長城彩雲體繁": "Great Wall CaiYun TC",
    "广告位待租": "Ad slot available",
    "预留广告位，后续可配置。": "Reserved ad slot; configurable in a later release.",
    "选择界面字体；默认字体使用微软雅黑 UI，也可切换其他已安装字体。": "Choose the interface font. The default font uses Microsoft YaHei UI; other installed fonts are available.",
    "（缺常用字）": " (incomplete glyphs)",
    "该字体缺少大量常用汉字，应用后界面可能出现空白；请安装完整字体文件。": "This font is missing many common Chinese glyphs; applying it may leave blanks. Please install a complete font file.",
    "该字体缺少大量常用汉字，未应用；请安装完整字体文件。": "This font is missing many common Chinese glyphs, so it was not applied. Please install a complete font file.",
    "正在切换字体": "Switching font",
    "正在应用字体，首次加载可能需要几秒…": "Applying the font; first load may take a few seconds…",
    "预设分享": "Preset sharing",
    "背景幻灯片一键制作": "Image slideshow setup",
    "预设导入、导出与分享将在后续版本提供；当前先在顶部菜单保留入口。": "Preset import, export and sharing will arrive in a later version. The current version keeps the entry in the top menu only.",
    "自制字体": "Custom Font",
    "自制字体工具为预留位置，后续版本接入。": "The custom font tool is a reserved slot and will be added in a later version.",
    "壁纸素材": "Wallpapers",
    "查看更多壁纸": "Browse more wallpapers",
    "打包下载": "Download pack",
    "壁纸素材库将在后续版本开放；当前仅预留入口。": "The wallpaper library will arrive in a later version. This is only a reserved entry for now.",
    "壁纸素材打包下载将在后续版本开放；当前仅预留入口。": "Wallpaper pack downloads will arrive in a later version. This is only a reserved entry for now.",
    "点击上方效果，在此查看动态预览": "Click an effect above to preview it here",
    "选择多张图片，软件会整理到独立文件夹，并直接应用为 Windows 桌面图片轮播。该功能不生成 MP4；Windows 原生幻灯片不会播放视频。": "Select multiple images. The app stages them in a separate folder and applies a native Windows desktop picture slideshow. It does not create an MP4; the Windows slideshow cannot play videos.",
    "切换间隔": "Interval",
    "随机顺序": "Shuffle order",
    "关闭": "Close",
    "应用为桌面幻灯片": "Apply as desktop slideshow",
    "请至少选择一张图片。": "Please select at least one image.",
    "已选择 {n} 张图片。": "{n} images selected.",
    "应用幻灯片失败：{error}": "Could not apply the slideshow: {error}",
    "已应用 {n} 张图片，每 {seconds} 秒切换；可在 Windows 个性化背景设置中调整。": "Applied {n} images with a {seconds}-second interval. You can adjust it later in Windows personalization settings.",
    "10 秒": "10 seconds",
    "30 秒": "30 seconds",
    "1 分钟": "1 minute",
    "5 分钟": "5 minutes",
    "图片文件 (*.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff);;所有文件 (*.*)": "Image files (*.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff);;All files (*.*)",

    # Category
    "← 返回首页": "← Back to home",
    "分类": "Category",
    "搜索": "Search",
    "搜索效果名称或标签…": "Search effects…",
    "加入制作队列": "Add to queue",
    "开始制作": "Start rendering",
    "加入批量制作队列": "Add to batch queue",
    "添加图片": "Add images",
    "随机选择一个效果生成": "Random effect",
    "在当前分类或搜索结果中随机选择一个效果，并加入制作队列。": "Randomly pick an effect from the current category or search results and add it to the queue.",
    "没有匹配的效果": "No matching effects",
    "请更换关键词，或清空搜索框查看当前分类全部效果。": "Try another keyword or clear the search box to see all effects in this category.",
    "款已确认效果": "confirmed effects",

    # Queue
    "制作队列": "Render queue",
    "查看失败原因": "View failure reason",
    "打开成品文件夹": "Open output folder",
    "查看日志": "View logs",
    "默认顺序制作；可暂停后续任务、取消当前任务、移除等待项，或只重试失败任务。": "Tasks run sequentially by default. You can pause upcoming tasks, cancel the current task, remove waiting items or retry only failed tasks.",
    "总任务": "Total",
    "等待中": "Waiting",
    "制作中": "Rendering",
    "成功": "Completed",
    "完成": "Completed",
    "已完成": "Completed",
    "失败": "Failed",
    "总进度": "Overall progress",
    "暂停队列": "Pause queue",
    "继续队列": "Resume queue",
    "取消当前": "Cancel current",
    "重试所选": "Retry selected",
    "重试全部失败": "Retry all failed",
    "移除所选": "Remove selected",
    "清除已结束": "Clear finished",
    "刷新": "Refresh",
    "状态": "Status",
    "类型": "Type",
    "效果 / 图片": "Effect / Image",
    "进度 / 当前阶段": "Progress / Stage",
    "结果 / 错误": "Result / Error",
    "操作": "Action",
    "批量": "Batch",
    "单文件": "Single",
    "已取消": "Canceled",
    "未完成": "Incomplete",
    "已完成：": "Completed: ",
    "移除": "Remove",
    "取消": "Cancel",
    "重试": "Retry",
    "打开": "Open",
    "暂时不能移除": "Cannot remove yet",
    "正在制作的任务请先取消，再移除。": "Cancel the running task before removing it.",
    "任务未完成": "Task incomplete",
    "有任务未完成，可在制作队列中查看提示。": "Some tasks did not complete. Check the render queue for details.",
    "有任务未完成，可在制作队列中查看原因并重试。": "Some tasks did not complete. Check the queue for details and retry.",
    "队列全部结束。": "The queue has finished.",
    "正在准备制作": "Preparing render",
    "正在检查图片尺寸与画幅…": "Checking image size and aspect ratio…",
    "正在检查图片比例…": "Checking image ratio…",
    "正在检查输出目录并创建制作任务…": "Checking the output folder and creating the task…",
    "正在启动编码并打开制作队列…": "Starting encoding and opening the render queue…",
    "正在创建制作任务…": "Creating the render task…",
    "使用软件默认字体，自动选择本机合适的中文字体。": "Use the app default font and automatically choose a suitable Chinese font on this computer.",
    "检测到 4:3 图片，建议切换 4:3": "4:3 image detected. Switch to 4:3?",
    "单张预计约 {time}（仅供参考）": "About {time} per image (estimate only)",
    "预计 {time}/张": "~{time}/image",
    "{n} 秒": "{n} sec",
    "{n}秒": "{n}s",
    "{m} 分 {s} 秒": "{m} min {s} sec",
    "{m}分{s}秒": "{m}m{s}s",
    "{h} 小时 {m} 分": "{h} h {m} min",
    "{h}小时{m}分": "{h}h{m}m",
    "已用 {elapsed} · 正在估算剩余时间": "Elapsed {elapsed} · estimating time remaining",
    "已用 {elapsed} · 预计剩余 {eta}": "Elapsed {elapsed} · about {eta} left",
    "当前预计剩余 {eta}": "Current task: about {eta} left",
    "{current}；队列全部完成约 {total}": "{current}; the whole queue will take about {total}",
    "批量任务选择统一比例": "Choose one ratio for the batch",
    "本批图片检测到不同比例，批量任务需要统一输出比例。\n\n4:3 图片：{four} 张\n16:9 或其他横图：{other} 张\n\n请选择本批统一按哪种比例制作；未选中比例的图片会居中裁切到对应画布，特效也会按该画幅重新排布。": "This batch contains different ratios, so all tasks must use one output ratio.\n\n4:3 images: {four}\n16:9 or other landscape images: {other}\n\nChoose the ratio for this batch. Images that do not match it will be center-cropped to that canvas, and effects will be relaid out for the selected frame.",
    "其中 {count} 张为其他比例，后续还会单独提示裁切方式。": "{count} image(s) use another ratio; the crop choice will be confirmed separately.",
    "统一 16:9": "Use 16:9",
    "统一 4:3": "Use 4:3",
    "已取消批量制作，请重新选择统一的输出比例。": "Batch rendering canceled. Please choose one output ratio again.",

    # History
    "制作历史": "Render history",
    "时间": "Time",
    "效果": "Effect",
    "规格": "Resolution",
    "源图片": "Source image",
    "成品路径": "Output path",
    "打开所选文件夹": "Open selected folder",
    "刷新历史": "Refresh history",

    # Menu
    "文件": "File",
    "选择单张图片…": "Choose one image…",
    "选择多张图片（批量）…": "Choose multiple images (batch)…",
    "打开输出目录": "Open output folder",
    "打开日志目录": "Open log folder",
    "打开历史记录目录": "Open history folder",
    "退出": "Exit",
    "视图": "View",
    "单文件制作首页": "Single-file home",
    "批量制作首页": "Batch home",
    "制作队列": "Render queue",
    "制作历史": "Render history",
    "帮助": "Help",
    "使用说明": "Usage guide",
    "检查更新": "Check for updates",
    "提交 Bug": "Report a bug",
    "功能建议": "Suggest a feature",
    "反馈邮箱": "Feedback email",
    "GitHub 仓库": "GitHub repository",
    "作者主页": "Author profile",
    "反馈与链接": "Feedback & links",
    "Bug、功能建议、邮箱和 GitHub 链接集中在这里。": "Bug reports, feature requests, email and GitHub links are grouped here.",
    "提交 Bug / 功能建议（邮件）": "Report a bug / suggest a feature (email)",
    "GitHub 作者主页 / 软件仓库": "GitHub author profile / software repository",
    "软件仓库测试完善后公开；当前先打开作者主页。": "The software repository will be public after testing; the author profile opens for now.",
    "导出诊断包": "Export diagnostics",
    "关于": "About",

    # Dialogs / status
    "图片分辨率较低": "Low image resolution",
    "检查到图片分辨率不足 720p，视频效果有限。\n是否还需要进行任务？": "The image resolution is below 720p, so the video effect may be limited.\nDo you want to continue the task?",
    "已取消制作，请更换为更清晰的图片。": "Rendering canceled. Please replace the image with a clearer one.",
    "图片比例非常规，是否更换？": "Unusual image ratio. Replace the image?",
    "检测到以下图片比例非常规。\n\nv0.5 暂不支持竖版、方形成品，当前仅支持 16:9 与 4:3 横版输出。选择“否，按推荐继续”后，会先将图片居中裁剪到 {ratio} 特效画布，特效也会按该画幅重新排布并铺满画面；竖屏、方形或其他非常规比例都按居中裁切处理，可能裁掉较多主体。\n\n是否需要更换图片？\n\n选择“是，更换图片”将取消本次制作，你可以换用常规横图后重新开始；选择“否，按推荐继续”将按推荐裁切方案继续制作。\n\n以下图片：": "Some images below have an unusual aspect ratio.\n\nv0.5 does not support portrait or square outputs; only 16:9 and 4:3 landscape outputs are available. If you choose \"No, continue with recommended fit\", the image will first be center-cropped to the {ratio} effect canvas, and the effect will be relaid out for that ratio and fill the frame. Portrait, square, and other unusual ratios use center cropping and may remove a large part of the subject.\n\nDo you want to replace the image?\n\nChoose \"Yes, replace image\" to cancel this task and use a normal landscape image. Choose \"No, continue with recommended fit\" to continue with the recommended crop.\n\nImages:",
    "选择 {ratio} 成品时，特效会按 {ratio} 画布重新排布并铺满画面；图片居中裁切，不做模糊补边。": "For {ratio} output, effects are relaid out for the {ratio} canvas and fill the frame; the image is center-cropped with no blurred fill.",
    "是，更换图片": "Yes, replace image",
    "否，按推荐继续": "No, continue with recommended fit",
    "已取消制作，请更换为常规横图后再试。": "Rendering canceled. Please replace it with a normal landscape image and try again.",
    "输出目录不可用": "Output folder unavailable",
    "当前输出目录无法创建或写入，请更换为本机可访问的文件夹后再制作。": "The output folder cannot be created or written to. Choose a folder accessible on this computer.",
    "输出目录不可用，请更换为本机可访问的文件夹后再制作。": "The output folder is unavailable. Choose a folder accessible on this computer.",
    "文件夹不存在": "Folder does not exist",
    "这个成品文件夹还不存在，可能任务尚未完成或已被移动。": "This output folder does not exist yet. The task may still be running or the folder may have been moved.",
    "无法打开文件夹": "Cannot open folder",
    "文件夹打开失败，请检查路径是否有效，或手动到资源管理器中查看。": "The folder could not be opened. Check the path or open it manually in File Explorer.",
    "系统拒绝打开该文件夹。": "The system refused to open this folder.",
    "导出诊断包": "Export diagnostics",
    "诊断包导出失败": "Diagnostics export failed",
    "诊断包未能导出，请先打开日志目录查看是否有正在占用的文件。": "The diagnostics bundle could not be exported. Open the log folder and check for files currently in use.",
    "诊断包已生成": "Diagnostics bundle created",
    "诊断包已保存。它包含版本信息、设置、历史和最近日志，可在反馈问题时发送。\n\n是否立即打开所在文件夹？": "The diagnostics bundle was saved. It includes version information, settings, history and recent logs, and can be sent when reporting an issue.\n\nOpen its folder now?",
    "正在检查 GitHub 更新…": "Checking GitHub for updates…",
    "更新检查完成。": "Update check completed.",
    "发现新版本": "New version available",
    "检查更新": "Check for updates",
    "当前已是最新版本 v{VERSION}。": "You are already using the latest version v{VERSION}.",
    "更新检查失败。": "Update check failed.",
    "暂时无法访问 GitHub 更新接口。\n是否手动打开 Releases 页面？": "The GitHub update service is temporarily unavailable.\nOpen the Releases page manually?",
    "确认退出": "Confirm exit",
    "队列中还有等待或正在制作的任务。退出会停止当前制作并清空本次队列，已生成的成品不会删除。确定退出吗？": "There are waiting or running tasks. Exiting will stop rendering and clear this queue; completed videos will not be deleted. Exit anyway?",
    "制作中，请稍候": "Rendering, please wait",
    "正在准备图片": "Preparing image",
    "正在准备制作环境": "Preparing render environment",
    "正在加载效果": "Loading effect",
    "正在制作动画": "Rendering animation",
    "正在检查成片": "Checking finished video",
    "正在完成": "Finishing",
    "处理中": "Processing",
    "排队中": "Queued",
    "失败，可查看原因": "Failed. See details for the reason.",
    "已取消，队列已暂停": "Canceled; queue paused.",
    "当前任务完成后暂停": "Pause after the current task finishes",
    "正在取消…": "Canceling…",
    "成片未通过质量检查，详细原因已写入任务日志。": "The video did not pass quality checks. See the task log for details.",
    "制作过程中出现问题，详细原因已写入任务日志。": "A problem occurred during rendering. See the task log for details.",
    "制作失败，详细原因已写入任务日志。": "Rendering failed. See the task log for details.",

    # Star banner and home support card
    "来 GitHub 给我点个小星星吧 ★": "Please star me on GitHub ★",
    "去 GitHub": "Open GitHub",
    "支持一下作者": "Support the author",
    "去 GitHub 点个星星吧！": "Give us a star on GitHub!",
    "打开 GitHub": "Open GitHub",
    "表情包位": "Meme slot",
    "选择图片 → 预览效果 → 点击制作；多图可使用批量队列。": "Choose an image → preview effects → create. Use the batch queue for multiple images.",
    "3步制作流程：选择图片 → 预览效果 → 点击制作": "3 steps: choose an image → preview effects → click create",
    "点击打开作者 GitHub 主页；后续可在 assets/support 放入表情包。": "Open the author's GitHub profile; add a meme later in assets/support.",
    "软件仓库测试完善后公开；当前先打开作者主页。": "The software repository will be public after testing; the author profile opens for now.",
    "GitHub 仓库尚未公开，当前先打开作者主页；仓库公开后会自动指向项目页。": "The software repository is not public yet, so this opens the author profile for now. It will point to the project page after release.",

    # Queue waiting promo slots
    "工具": "Tools",
    "更多开发工具": "More dev tools",
    "作者整理的 Agent 规则、自动化脚本与实用工具，等待时可逛逛。": "Agent rules, automation scripts and practical utilities curated by the author. Take a look while rendering.",
    "查看工具": "View tools",
    "打开作者 GitHub 公开仓库列表": "Open the author's public GitHub repositories",
    "主页": "Home",
    "作者主页与反馈": "Author home & feedback",
    "查看项目动态、使用说明，或通过 GitHub 反馈问题。": "Check project updates and guides, or report an issue on GitHub.",
    "打开主页": "Open home",
    "打开作者 GitHub 主页；若已配置独立个人网站，将自动优先打开": "Open the author's GitHub profile; an independent personal website will be preferred when configured.",

    # v072 compact queue and inline decisions
    "失败原因": "Error",
    "成品文件夹": "Output folder",
    "日志": "Logs",
    "更多：": "More:",
    "更多工具": "More tools",
    "个人主页": "Profile",
    "打开作者的工具与项目列表": "Open the author's tools and project list",
    "打开作者个人主页": "Open the author's profile",
    "顺序制作；可暂停、取消、重试或移除。": "Renders in order; pause, cancel, retry or remove items.",
    "重试失败": "Retry failed",
    "清除结束": "Clear finished",
    "正在制作的任务请先取消，再移除。": "Cancel the running task before removing it.",
    "失败原因已在下方展开，可重试该任务。": "The error is shown below. You can retry this task.",
    "请先选择一条失败任务。": "Select a failed task first.",
    "继续制作": "Continue",
    "更换图片": "Replace image",
    "统一 16:9": "Use 16:9",
    "统一 4:3": "Use 4:3",
    "取消": "Cancel",
    "按推荐继续": "Continue with recommended",
    "检测到以下图片比例非常规。\n\nv0.5 暂不支持竖版、方形成品，当前仅支持 16:9 与 4:3 横版输出。选择“按推荐继续”后，会先将图片居中裁剪到 {ratio} 特效画布，特效也会按该画幅重新排布并铺满画面；竖屏、方形或其他非常规比例都按居中裁切处理，可能裁掉较多主体。\n\n选择“更换图片”将取消本次制作，你可以换用常规横图后重新开始。\n\n以下图片：": "Some images below have an unusual aspect ratio.\n\nv0.5 does not support portrait or square outputs; only 16:9 and 4:3 landscape outputs are available. If you choose \"Continue with recommended\", the image will first be center-cropped to the {ratio} effect canvas, and the effect will be relaid out for that ratio and fill the frame. Portrait, square, and other unusual ratios use center cropping and may remove a large part of the subject.\n\nChoose \"Replace image\" to cancel this task and use a normal landscape image.\n\nImages:",
    "文件夹不存在，可能任务尚未完成或已被移动。": "The folder does not exist yet; the task may still be running or the folder may have been moved.",
    "文件夹打开失败，请检查路径或手动打开资源管理器。": "The folder could not be opened. Check the path or open File Explorer manually.",
    "诊断包导出失败，请查看日志目录。": "Diagnostics export failed. Check the log folder.",
    "诊断包已保存，包含版本信息、设置、历史和最近日志，可在反馈问题时发送。": "The diagnostics bundle was saved with version information, settings, history and recent logs, and can be sent when reporting an issue.",
    "打开文件夹": "Open folder",
    "知道了": "Got it",
    "当前已是最新版本 v{VERSION}。": "You are already using the latest version v{VERSION}.",
    "暂时无法访问 GitHub 更新接口，可稍后重试，或手动打开 Releases 页面。": "The GitHub update service is temporarily unavailable. Try again later or open the Releases page manually.",
    "打开 Releases": "Open Releases",
    "打开下载页": "Open download page",
    "稍后": "Later",
    "队列中还有等待或正在制作的任务。退出会停止当前制作并清空本次队列，已生成的成品不会删除。": "There are waiting or running tasks. Exiting will stop rendering and clear this queue; completed videos will not be deleted.",
    "退出并停止": "Exit and stop",

    # About / usage titles
    "关于": "About",
}

DYNAMIC_RULES: list[tuple[re.Pattern[str], Callable[[re.Match[str]], str]]] = [
    (re.compile(r"^图片动效 pic-motion v(.+)$"), lambda m: f"Pic-Motion v{m.group(1)}"),
    (re.compile(r"^壁纸动效 Wallpaper Motion v(.+)$"), lambda m: f"Wallpaper Motion v{m.group(1)}"),
    (re.compile(r"^已添加 (\d+) 张图片到批量列表。$"), lambda m: f"Added {m.group(1)} image(s) to the batch list."),
    (re.compile(r"^粘贴添加 (\d+) 张图片。$"), lambda m: f"Pasted {m.group(1)} image(s)."),
    (re.compile(r"^已加入 (\d+) 个批量任务：(.+) / (1080p|720p)(?: · (16:9|4:3))?$"),
     lambda m: f"Added {m.group(1)} batch task(s): {tr(m.group(2))} / {m.group(3)}"
               + (f" · {m.group(4)}" if m.group(4) else "")),
    (re.compile(r"^已加入制作队列：(.+) / (1080p|720p)(?: · (16:9|4:3))?$"),
     lambda m: f"Added to queue: {tr(m.group(1))} / {m.group(2)}"
               + (f" · {m.group(3)}" if m.group(3) else "")),
    (re.compile(r"^(\d+) 款已确认效果$"), lambda m: f"{m.group(1)} confirmed effects"),
    (re.compile(r"^(.+)\n(\d+) 款效果$"), lambda m: f"{tr_category(m.group(1))}\n{m.group(2)} effects"),
    (re.compile(r"^时长约 ([\d.]+) 秒 · 分类：(.+)$"), lambda m: f"About {m.group(1)}s · Category: {tr_category(m.group(2))}"),
    (re.compile(r"^制作中 (\d+)%：(.+)$"), lambda m: f"Rendering {m.group(1)}%: {tr(m.group(2))}"),
    (re.compile(r"^完成：(.+) → (.+)$"), lambda m: f"Completed: {tr(m.group(1))} → {m.group(2)}"),
    (re.compile(r"^已完成：(.+)$"), lambda m: f"Completed: {m.group(1)}"),
    (re.compile(r"^正在制作动画（(\d+)/(\d+)）$"), lambda m: f"Rendering animation ({m.group(1)}/{m.group(2)})"),
    (re.compile(r"^当前已是最新版本 v(.+?)。$"), lambda m: f"You are already using the latest version v{m.group(1)}."),
    (re.compile(r"^当前版本 v(.+?)，最新版本 v(.+?)。\n是否打开 GitHub Release 下载页？$"),
     lambda m: f"Current version v{m.group(1)}. Latest version v{m.group(2)}.\nOpen the GitHub Release download page?"),
    (re.compile(r"^(.+?)：(.+?)（(\d+)%）$"), lambda m: f"{tr_effect_name(m.group(1))}: {tr(m.group(2))} ({m.group(3)}%)"),
    (re.compile(r"^(\d+)%$"), lambda m: f"{m.group(1)}%"),
    (re.compile(r"^(.+)\n(.+)$"), lambda m: _translate_effect_cell(m.group(1), m.group(2))),
]


USAGE_EN = """
<b>Pic-Motion v{version}</b><br>
Image motion and video wallpaper maker · Make Album Wallpapers Come Alive<br><br>
1. The home page defaults to <b>Single file</b>: choose, drag in, or paste one still image with Ctrl+V.<br>
2. Click <b>Open batch mode</b> on the home page to add multiple images. They share one effect and render in queue order.<br>
3. Choose 1080p or 720p resolution, with 16:9 or 4:3 ratio. For 4:3, effects are relaid out for the 4:3 canvas and fill the frame; the image is center-cropped with no blurred fill.<br>
4. Open an effect category and preview it on the right. Click <b>Start rendering</b> for one image or <b>Add to batch queue</b> for batch mode.<br>
5. The queue runs sequentially. You can pause upcoming tasks, remove waiting items, retry failed items, or cancel the current task.<br>
6. When finished, open the independent output folder. It contains only the final video; reports, covers and logs are archived in the local history folder. v0.5 does not support portrait or square outputs; only 16:9 and 4:3 landscape outputs are available. Common landscape ratios are automatically center-cropped to the selected effect canvas. Portrait, square, and other unusual ratios prompt whether to replace them; choosing No center-crops to the selected canvas, and 4:3 effects are relaid out for the 4:3 frame.<br>
7. Rendering time depends on image complexity and computer performance.<br><br>
<b>Feedback and updates:</b> the Help menu provides diagnostics export, a grouped Feedback & links menu, logs, history, update checks and email.
"""

ABOUT_EN = """
<b>Pic-Motion</b><br>
Image motion and video wallpaper maker · Make Album Wallpapers Come Alive<br>
Version: v{version}<br>
Author: <a href="{author}">{author}</a><br>
Feedback email: {email}<br>
GitHub repository: coming after testing<br><br>
A collection of confirmed dynamic wallpaper effects in multiple categories, with batch queue, preview, reports, history and log folders.<br>
Local rendering only; images are not uploaded.
"""


def tr_category(name: str) -> str:
    source = str(name or "").strip()
    if LANG == "zh-TW":
        return to_traditional_chinese(source)
    if LANG != "en":
        return source
    return _CATEGORY_EN.get(source, source)


def tr_category_short(name: str) -> str:
    source = str(name or "").strip()
    if LANG == "zh-TW":
        short_source = _CATEGORY_SHORT_ZH.get(source, source)
        return to_traditional_chinese(short_source)
    if LANG != "en":
        return _CATEGORY_SHORT_ZH.get(source, source)
    return _CATEGORY_SHORT_EN.get(source, tr_category(source))


def tr_category_title(name: str) -> str:
    """Category page title uses one-line labels; home buttons may use line breaks."""
    return tr_category_short(name).replace("\n", " ")


def tr_effect_name(name: str) -> str:
    source = str(name or "").strip()
    if LANG == "zh-TW":
        return to_traditional_chinese(source)
    if LANG != "en":
        return source
    return _EFFECT_EN.get(source, source)


def tr_effect_short_name(effect_id: str, fallback_name: str) -> str:
    """Return the compact chip label; full names remain available elsewhere."""
    effect_id = str(effect_id or "")
    fallback = str(fallback_name or "").strip()
    if LANG == "en":
        return _EFFECT_SHORT_EN.get(effect_id) or tr_effect_name(fallback)
    source = _EFFECT_SHORT_ZH.get(effect_id, fallback)
    if LANG == "zh-TW":
        return to_traditional_chinese(source)
    return source


def _translate_effect_cell(first: str, second: str) -> str:
    translated = tr_effect_name(first)
    if translated != first:
        return f"{translated}\n{second}"
    return f"{first}\n{second}"


def _is_chinese(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in str(text or ""))


def tr(text: Any, **kwargs: Any) -> str:
    if text is None:
        return ""
    value = str(text)
    if kwargs:
        try:
            value = value.format(**kwargs)
        except Exception:
            pass
    if LANG == "zh-TW" and value:
        return to_traditional_chinese(value)
    if LANG != "en" or not value:
        return value
    if (
        value.startswith("<b>图片动效 pic-motion v")
        or value.startswith("<b>壁纸动效 Wallpaper Motion v")
    ) and "1. 首页默认" in value:
        return USAGE_EN.format(version=VERSION)
    if value.startswith("<b>图片动效 pic-motion</b>") or value.startswith("<b>壁纸动效 Wallpaper Motion</b>"):
        return ABOUT_EN.format(version=VERSION, author=AUTHOR, email=EMAIL, repo=REPO_URL)
    if value in TRANSLATIONS:
        return TRANSLATIONS[value]
    for pattern, renderer in DYNAMIC_RULES:
        match = pattern.fullmatch(value)
        if match:
            try:
                return renderer(match)
            except Exception:
                pass
    # 目录、效果名等固定词在长句中出现时做最长匹配替换。
    result = value
    replacements = list(_CATEGORY_EN.items()) + list(_EFFECT_EN.items()) + list(_DESCRIPTION_EN.items())
    for zh, en in sorted(replacements, key=lambda item: len(item[0]), reverse=True):
        if zh and zh in result:
            result = result.replace(zh, en)
    if result != value:
        return result
    return value


def set_language(language: str) -> None:
    global LANG
    normalized = str(language or "zh").strip().lower().replace("_", "-")
    if normalized.startswith("en"):
        LANG = "en"
    elif normalized in {"zh-tw", "zh-hk", "zh-hant", "tw", "hk", "hant"}:
        LANG = "zh-TW"
    else:
        LANG = "zh"


def language() -> str:
    return LANG


def _remember(obj: Any, source: str, kind: str = "text") -> None:
    if not isinstance(source, str) or not source:
        return
    try:
        if isinstance(obj, (QTableWidgetItem, QListWidgetItem)):
            if kind == "tooltip":
                _ITEM_TOOLTIP_SOURCES[obj] = source
                obj.setData(_TOOLTIP_SOURCE_ROLE, source)
            else:
                _ITEM_SOURCES[obj] = source
                obj.setData(_SOURCE_ROLE, source)
        elif hasattr(obj, "setProperty"):
            property_name = "i18n_tooltip_source" if kind == "tooltip" else "i18n_source"
            if obj.property(property_name) is None:
                obj.setProperty(property_name, source)
    except Exception:
        pass


def _source_of(obj: Any, current: str = "", kind: str = "text") -> str:
    try:
        # QMenuBar 的菜单标题同时存在于 QMenu 和其 menuAction 上。繁体切换后，
        # QMenu 会先把关联 QAction 文本改成繁体；这里优先沿用 QMenu 上保存的源文案，
        # 避免 QAction 把繁体当前值误记成下一次语言切换的源文本。
        if kind == "text" and isinstance(obj, QAction) and obj.menu() is not None:
            menu_source = obj.menu().property("i18n_source")
            if menu_source:
                return str(menu_source)
        if isinstance(obj, (QTableWidgetItem, QListWidgetItem)):
            if kind == "tooltip":
                source = obj.data(_TOOLTIP_SOURCE_ROLE) or _ITEM_TOOLTIP_SOURCES.get(obj)
            else:
                source = obj.data(_SOURCE_ROLE) or _ITEM_SOURCES.get(obj)
            if source:
                return str(source)
        elif hasattr(obj, "property"):
            property_name = "i18n_tooltip_source" if kind == "tooltip" else "i18n_source"
            source = obj.property(property_name)
            if source:
                return str(source)
    except Exception:
        pass
    return str(current or "")


def _remember_current_if_chinese(obj: Any, current: Any = "", kind: str = "text") -> None:
    if not isinstance(current, str) or not current or not _is_chinese(current):
        return
    try:
        existing = _source_of(obj, "", kind)
        if not existing:
            _remember(obj, current, kind)
    except Exception:
        pass


def _is_skipped(obj: Any) -> bool:
    try:
        if isinstance(obj, (QTableWidgetItem, QListWidgetItem)):
            return bool(obj.data(_SKIP_ROLE))
        if hasattr(obj, "property"):
            return bool(obj.property("i18n_skip"))
    except Exception:
        return False
    return False


def mark_skip(obj: Any) -> None:
    """Mark paths, file names or other machine-readable text as non-translatable."""
    try:
        if isinstance(obj, (QTableWidgetItem, QListWidgetItem)):
            obj.setData(_SKIP_ROLE, True)
        elif hasattr(obj, "setProperty"):
            obj.setProperty("i18n_skip", True)
    except Exception:
        pass


def mark_tooltip_skip(obj: Any) -> None:
    """Keep a tooltip verbatim, for example a full filesystem path."""
    try:
        if isinstance(obj, (QTableWidgetItem, QListWidgetItem)):
            obj.setData(_SKIP_TOOLTIP_ROLE, True)
        elif hasattr(obj, "setProperty"):
            obj.setProperty("i18n_skip_tooltip", True)
    except Exception:
        pass


def _is_tooltip_skipped(obj: Any) -> bool:
    try:
        if isinstance(obj, (QTableWidgetItem, QListWidgetItem)):
            return bool(obj.data(_SKIP_TOOLTIP_ROLE))
        if hasattr(obj, "property"):
            return bool(obj.property("i18n_skip_tooltip"))
    except Exception:
        return False
    return False


def tr_status(value: Any) -> str:
    key = str(value or "").strip()
    return tr(_STATUS_ZH.get(key, key))


def _patch_method(cls: type, method_name: str, source_kind: str) -> None:
    original = getattr(cls, method_name, None)
    if original is None or getattr(original, "_i18n_patched", False):
        return

    def wrapper(self, *args, **kwargs):
        source: str | None = None
        if source_kind == "text" and args and isinstance(args[0], str):
            source = args[0]
        elif source_kind == "placeholder" and args and isinstance(args[0], str):
            source = args[0]
        elif source_kind == "tooltip" and args and isinstance(args[0], str):
            source = args[0]
        elif source_kind == "title" and args and isinstance(args[0], str):
            source = args[0]
        elif source_kind == "format" and args and isinstance(args[0], str):
            source = args[0]
        elif source_kind == "menu_title" and args and isinstance(args[0], str):
            source = args[0]
        if source is not None and not _RESTORING and not _is_skipped(self):
            _remember(self, source, "tooltip" if source_kind == "tooltip" else "text")
            if LANG != "zh":
                translated = tr(source)
                if args:
                    args = (translated,) + tuple(args[1:])
                else:
                    kwargs[{"text": "text", "placeholder": "text", "tooltip": "text", "title": "title", "format": "format", "menu_title": "title"}[source_kind]] = translated
        return original(self, *args, **kwargs)

    wrapper._i18n_patched = True  # type: ignore[attr-defined]
    setattr(cls, method_name, wrapper)


def _patch_table_headers() -> None:
    original = QTableWidget.setHorizontalHeaderLabels
    if getattr(original, "_i18n_patched", False):
        return

    def wrapper(self, labels):
        labels = [str(x) for x in labels]
        self.setProperty("i18n_header_sources", json.dumps(labels, ensure_ascii=False))
        if LANG != "zh" and not _RESTORING:
            labels = [tr(x) for x in labels]
        return original(self, labels)

    wrapper._i18n_patched = True  # type: ignore[attr-defined]
    QTableWidget.setHorizontalHeaderLabels = wrapper


def _patch_menu_add() -> None:
    for cls in (QMenuBar, QMenu):
        original = cls.addMenu
        if getattr(original, "_i18n_patched", False):
            continue

        def make(orig):
            def wrapper(self, *args, **kwargs):
                source = args[0] if args and isinstance(args[0], str) else None
                if source and not _RESTORING and LANG != "zh":
                    args = (tr(source),) + tuple(args[1:])
                menu = orig(self, *args, **kwargs)
                # addMenu(title) 返回的是新 QMenu；源文案必须记在菜单对象上，
                # 否则嵌套子菜单会覆盖父菜单标题的翻译来源。
                if source and isinstance(menu, QMenu):
                    _remember(menu, source)
                return menu
            wrapper._i18n_patched = True  # type: ignore[attr-defined]
            return wrapper

        cls.addMenu = make(original)


def _patch_message_boxes() -> None:
    for name in ("warning", "information", "critical", "question", "about"):
        original = getattr(QMessageBox, name)
        if getattr(original, "_i18n_patched", False):
            continue

        def make(orig):
            def wrapper(*args, **kwargs):
                if len(args) >= 3 and isinstance(args[1], str) and isinstance(args[2], str):
                    args = (args[0], tr(args[1]), tr(args[2])) + tuple(args[3:])
                return orig(*args, **kwargs)
            wrapper._i18n_patched = True  # type: ignore[attr-defined]
            return wrapper

        setattr(QMessageBox, name, make(original))

    original_exec = QMessageBox.exec
    if not getattr(original_exec, "_i18n_patched", False):
        def exec_wrapper(self):
            if LANG == "en":
                role_text = {
                    QMessageBox.AcceptRole: "OK",
                    QMessageBox.RejectRole: "Cancel",
                    QMessageBox.YesRole: "Yes",
                    QMessageBox.NoRole: "No",
                    QMessageBox.ApplyRole: "Apply",
                    QMessageBox.ResetRole: "Reset",
                    QMessageBox.HelpRole: "Help",
                }
            elif LANG == "zh-TW":
                role_text = {
                    QMessageBox.AcceptRole: "確定",
                    QMessageBox.RejectRole: "取消",
                    QMessageBox.YesRole: "是",
                    QMessageBox.NoRole: "否",
                    QMessageBox.ApplyRole: "套用",
                    QMessageBox.ResetRole: "重設",
                    QMessageBox.HelpRole: "說明",
                }
            else:
                role_text = {}
            for button in self.buttons():
                role = self.buttonRole(button)
                if role in role_text:
                    button.setText(role_text[role])
            return original_exec(self)
        exec_wrapper._i18n_patched = True  # type: ignore[attr-defined]
        QMessageBox.exec = exec_wrapper


def _patch_file_dialogs() -> None:
    for name in ("getOpenFileName", "getOpenFileNames", "getExistingDirectory", "getSaveFileName"):
        original = getattr(QFileDialog, name)
        if getattr(original, "_i18n_patched", False):
            continue

        def make(orig):
            def wrapper(parent=None, caption="", *args, **kwargs):
                if isinstance(caption, str) and caption:
                    caption = tr(caption)
                return orig(parent, caption, *args, **kwargs)
            wrapper._i18n_patched = True  # type: ignore[attr-defined]
            return wrapper

        setattr(QFileDialog, name, make(original))


def install_i18n() -> None:
    global _INSTALLED
    if _INSTALLED:
        return
    _patch_method(QLabel, "setText", "text")
    _patch_method(QPushButton, "setText", "text")
    _patch_method(QRadioButton, "setText", "text")
    _patch_method(QCheckBox, "setText", "text")
    _patch_method(QLineEdit, "setPlaceholderText", "placeholder")
    _patch_method(QWidget, "setToolTip", "tooltip")
    _patch_method(QWidget, "setWindowTitle", "title")
    _patch_method(QGroupBox, "setTitle", "title")
    _patch_method(QMenu, "setTitle", "menu_title")
    _patch_method(QAction, "setText", "text")
    _patch_method(QAction, "setToolTip", "tooltip")
    _patch_method(QTableWidgetItem, "setText", "text")
    _patch_method(QTableWidgetItem, "setToolTip", "tooltip")
    _patch_method(QListWidgetItem, "setText", "text")
    _patch_method(QListWidgetItem, "setToolTip", "tooltip")
    _patch_method(QProgressBar, "setFormat", "format")
    _patch_method(QStatusBar, "showMessage", "text")
    _patch_table_headers()
    _patch_menu_add()
    _patch_message_boxes()
    _patch_file_dialogs()
    _INSTALLED = True


def _retranslate_widget(widget: QWidget) -> None:
    if _is_skipped(widget):
        return
    try:
        for getter_name in ("text", "title", "placeholderText", "windowTitle", "format"):
            getter = getattr(widget, getter_name, None)
            if callable(getter):
                try:
                    current = getter()
                except Exception:
                    current = ""
                if isinstance(current, str) and _is_chinese(current):
                    _remember_current_if_chinese(widget, current)
                    break

        current_tip = widget.toolTip()
        if current_tip:
            _remember_current_if_chinese(widget, current_tip, "tooltip")
            tip_source = _source_of(widget, current_tip, "tooltip")
            if tip_source:
                widget.setToolTip(tr(tip_source))

        if isinstance(widget, QLabel):
            source = _source_of(widget, widget.text())
            if source:
                widget.setText(tr(source))
        elif isinstance(widget, (QPushButton, QRadioButton, QCheckBox)):
            source = _source_of(widget, widget.text())
            if source:
                widget.setText(tr(source))
        elif isinstance(widget, QLineEdit):
            source = _source_of(widget, widget.placeholderText())
            if source:
                widget.setPlaceholderText(tr(source))
        elif isinstance(widget, QGroupBox):
            source = _source_of(widget, widget.title())
            if source:
                widget.setTitle(tr(source))
        elif isinstance(widget, QMenu):
            source = _source_of(widget, widget.title())
            if source:
                widget.setTitle(tr(source))
        elif isinstance(widget, QProgressBar):
            source = _source_of(widget, widget.format())
            if source:
                widget.setFormat(tr(source))
        else:
            title_source = _source_of(widget, widget.windowTitle())
            if title_source and widget.windowTitle():
                widget.setWindowTitle(tr(title_source))

        if isinstance(widget, QTableWidget):
            stored = widget.property("i18n_header_sources")
            if stored:
                try:
                    labels = json.loads(str(stored))
                    for col, label in enumerate(labels):
                        item = widget.horizontalHeaderItem(col)
                        if item is not None:
                            item.setText(tr(label))
                except Exception:
                    pass
            else:
                for col in range(widget.columnCount()):
                    item = widget.horizontalHeaderItem(col)
                    if item is not None:
                        source = _source_of(item, item.text())
                        item.setText(tr(source))
            for row in range(widget.rowCount()):
                for col in range(widget.columnCount()):
                    item = widget.item(row, col)
                    if item is not None and not _is_skipped(item):
                        _remember_current_if_chinese(item, item.text())
                        source = _source_of(item, item.text())
                        if source:
                            item.setText(tr(source))
                        tip = item.toolTip()
                        if tip and not _is_tooltip_skipped(item):
                            _remember_current_if_chinese(item, tip, "tooltip")
                            tip_source = _source_of(item, tip, "tooltip")
                            item.setToolTip(tr(tip_source))

        if isinstance(widget, QListWidget):
            for row in range(widget.count()):
                item = widget.item(row)
                if item is None or _is_skipped(item):
                    continue
                _remember_current_if_chinese(item, item.text())
                source = _source_of(item, item.text())
                if source:
                    item.setText(tr(source))
                tip = item.toolTip()
                if tip and not _is_tooltip_skipped(item):
                    _remember_current_if_chinese(item, tip, "tooltip")
                    tip_source = _source_of(item, tip, "tooltip")
                    item.setToolTip(tr(tip_source))
    except Exception:
        # 单个控件翻译失败不能影响切换语言和软件继续运行。
        pass


def retranslate_tree(root: QWidget) -> None:
    global _RESTORING
    if root is None:
        return
    _RESTORING = True
    try:
        widgets = [root] + root.findChildren(QWidget)
        for widget in widgets:
            _retranslate_widget(widget)
        for action in root.findChildren(QAction):
            if action.property("i18n_skip"):
                continue
            _remember_current_if_chinese(action, action.text())
            source = _source_of(action, action.text())
            if source:
                action.setText(tr(source))
            _remember_current_if_chinese(action, action.toolTip(), "tooltip")
            tip_source = _source_of(action, action.toolTip(), "tooltip")
            if tip_source and action.toolTip():
                action.setToolTip(tr(tip_source))
    finally:
        _RESTORING = False
