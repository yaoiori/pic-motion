# -*- coding: utf-8 -*-
"""图片画幅比例与横屏画布适配模式。

当前 26 个历史效果均按 16:9 横屏构图设计。这里只保存纯 Python 规则，
不依赖 Qt 或 PIL，方便 GUI、CLI 和渲染 worker 共用同一套判定。
"""
from __future__ import annotations

import math
from pathlib import Path

FIT_COVER = "cover"
FIT_CONTAIN_BLUR = "contain_blur"
FIT_MODES = {FIT_COVER, FIT_CONTAIN_BLUR}

TARGET_ASPECT_RATIO = 16.0 / 9.0
CANVAS_RATIO_16_9 = "16:9"
CANVAS_RATIO_4_3 = "4:3"
CANVAS_RATIO_OTHER = "other"
# 历史效果引擎以横屏构图为基础：16:9 直接渲染，4:3 会切换到 4:3 引擎画布
# 并同步改写脚本尺寸。入队前的宽高比安全范围仍按横屏 cover 规则判断。
# 常见横屏比例（4:3、3:2、16:10、16:9、21:9、2.35:1 等）可自动居中 cover；
# 竖屏、方图、接近方形的横图和极端超宽图在入队前提醒用户是否更换。
AUTO_COVER_MIN_RATIO = 1.30
AUTO_COVER_MAX_RATIO = 2.35
# 只把接近标准 4:3 的常见照片/截图识别为 4:3；3:2、16:10 等仍按通用横图处理。
FOUR_THREE_RATIO = 4.0 / 3.0
FOUR_THREE_TOLERANCE = 0.025


def aspect_ratio(width: int, height: int) -> float:
    width = int(width)
    height = int(height)
    if width <= 0 or height <= 0:
        raise ValueError("图片宽高必须为正数")
    return width / height


def is_safe_landscape_aspect(width: int, height: int) -> bool:
    """常见横屏比例可自动 cover；明显竖屏、方图或极端超宽比例需要先提醒。"""
    try:
        ratio = aspect_ratio(width, height)
    except ValueError:
        return False
    return AUTO_COVER_MIN_RATIO <= ratio <= AUTO_COVER_MAX_RATIO


def is_close_to_four_three(width: int, height: int, tolerance: float = FOUR_THREE_TOLERANCE) -> bool:
    """判断图片是否接近标准 4:3 横图，供单图建议和批量统一比例使用。"""
    try:
        ratio = aspect_ratio(width, height)
    except ValueError:
        return False
    return abs(ratio - FOUR_THREE_RATIO) / FOUR_THREE_RATIO <= tolerance


def classify_canvas_ratio(width: int, height: int) -> str:
    """把图片归入当前支持的 16:9、4:3 或其他比例。"""
    if is_close_to_four_three(width, height):
        return CANVAS_RATIO_4_3
    try:
        ratio = aspect_ratio(width, height)
    except ValueError:
        return CANVAS_RATIO_OTHER
    if abs(ratio - TARGET_ASPECT_RATIO) / TARGET_ASPECT_RATIO <= FOUR_THREE_TOLERANCE:
        return CANVAS_RATIO_16_9
    return CANVAS_RATIO_OTHER


def count_canvas_ratios(
    image_dimensions: list[tuple[str, int, int]] | tuple[tuple[str, int, int], ...],
) -> dict[str, int]:
    """统计可读图片的比例分类；损坏图片不计入，后续渲染链路仍会报错。"""
    counts = {CANVAS_RATIO_16_9: 0, CANVAS_RATIO_4_3: 0, CANVAS_RATIO_OTHER: 0}
    for _path, width, height in image_dimensions:
        counts[classify_canvas_ratio(width, height)] += 1
    return counts


def normalize_fit_mode(value: object) -> str:
    mode = str(value or "").strip()
    return mode if mode in FIT_MODES else FIT_COVER


def format_aspect_ratio(width: int, height: int) -> str:
    width = int(width)
    height = int(height)
    if width <= 0 or height <= 0:
        return "--"
    divisor = math.gcd(width, height)
    reduced_w, reduced_h = width // divisor, height // divisor
    if max(reduced_w, reduced_h) <= 24:
        return f"{reduced_w}:{reduced_h}"
    return f"{width / height:.2f}:1"


def format_aspect_details(
    mismatch_images: list[tuple[str, int, int]] | tuple[tuple[str, int, int], ...],
    max_items: int = 8,
) -> str:
    lines = [
        f"{Path(path).name}  ·  {width}x{height}  ·  {format_aspect_ratio(width, height)}"
        for path, width, height in mismatch_images[:max_items]
    ]
    remaining = len(mismatch_images) - max_items
    if remaining > 0:
        lines.append(f"... +{remaining}")
    return "\n".join(lines)
