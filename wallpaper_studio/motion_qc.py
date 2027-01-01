# -*- coding: utf-8 -*-
"""本地运动闭环与帧差 QC 工具。

v0.51 从 cinemagraph 机制调研中摘取可迁移的基础方法：

- 归一化时间 + 整数周期，供后续雪、尘埃、亮度呼吸、雾层等循环效果复用；
- 软 ROI 蒙版与粒子屏幕回绕，避免硬边和粒子在循环结尾跳变；
- 对正式成片做低分辨率灰度帧差，记录平均/最大相邻帧差、首末帧差和闭环参考值。

这里只做本机 NumPy/FFmpeg 分析，不调用云端 OCR、AI 修复或生成服务。
MAD 只描述像素变化，不代表视觉质量；闭环状态仅作为制作报告中的参考，
不替代 ffprobe、全片解码、抽帧和人工目检。
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path
from typing import Any

import numpy as np

from .media_tools import ffmpeg_path

# Windows 下由 pythonw/GUI 或测试进程直接调用时也不弹出控制台窗口。
_CREATE_NO_WINDOW = 0x08000000
_DEFAULT_SAMPLE_WIDTH = 320
_DEFAULT_SAMPLE_HEIGHT = 180


def closed_loop_cycles(
    duration_seconds: float,
    cycles_per_second: float,
    speed: float = 1.0,
) -> int:
    """把时长、频率和速度换算成整数周期，保证循环相位可闭合。"""
    duration = max(0.0, float(duration_seconds))
    frequency = max(0.0, float(cycles_per_second))
    speed_value = max(0.0, float(speed))
    if duration <= 0.0 or frequency <= 0.0 or speed_value <= 0.0:
        return 1
    return max(1, int(round(duration * frequency * speed_value)))


def periodic_phase(
    frame_index: int,
    frame_count: int,
    cycles: int | float = 1,
    phase_offset: float = 0.0,
) -> float:
    """返回第 ``frame_index`` 帧的周期相位。

    时间归一化使用 ``index / frame_count`` 而不是 ``index / (frame_count - 1)``：
    第 ``frame_count`` 帧在循环中对应第 0 帧，因此最后一帧之后的下一帧相位回到 0。
    """
    count = int(frame_count)
    if count <= 0:
        raise ValueError("frame_count must be positive")
    cycle_count = max(1, int(round(float(cycles))))
    index = int(frame_index) % count
    return float(2.0 * np.pi * cycle_count * (index / count) + float(phase_offset))


def soft_ellipse_mask(
    height: int,
    width: int,
    center: tuple[float, float] = (0.5, 0.5),
    radii: tuple[float, float] = (0.5, 0.5),
    feather: float = 0.18,
) -> np.ndarray:
    """生成归一化椭圆软蒙版，白色为活动区域。

    ``center`` 和 ``radii`` 都使用 0–1 的画面比例；``feather`` 是外圈羽化宽度，
    相对于椭圆半径。返回形状为 ``(height, width)``、dtype 为 float32 的数组。
    """
    h = int(height)
    w = int(width)
    if h <= 0 or w <= 0:
        raise ValueError("mask dimensions must be positive")

    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (x + 0.5) / w
    ny = (y + 0.5) / h
    cx, cy = float(center[0]), float(center[1])
    rx = max(1e-6, float(radii[0]))
    ry = max(1e-6, float(radii[1]))
    distance = np.sqrt(((nx - cx) / rx) ** 2 + ((ny - cy) / ry) ** 2)

    feather_value = float(np.clip(feather, 0.0, 0.95))
    if feather_value <= 0.0:
        return (distance <= 1.0).astype(np.float32)

    inner = max(0.0, 1.0 - feather_value)
    t = np.clip((distance - inner) / feather_value, 0.0, 1.0)
    smooth = t * t * (3.0 - 2.0 * t)
    return (1.0 - smooth).astype(np.float32)


def blend_with_mask(
    base: np.ndarray,
    effect_layer: np.ndarray,
    mask: np.ndarray,
) -> np.ndarray:
    """按单通道或三通道软蒙版把效果层混合回底图，返回 uint8 图像。"""
    base_array = np.asarray(base, dtype=np.float32)
    effect_array = np.asarray(effect_layer, dtype=np.float32)
    mask_array = np.asarray(mask, dtype=np.float32)

    if base_array.shape != effect_array.shape:
        raise ValueError("base and effect_layer must have the same shape")
    if mask_array.ndim == 2:
        mask_array = mask_array[:, :, None]
    if mask_array.shape[0:2] != base_array.shape[0:2]:
        raise ValueError("mask spatial shape must match the image")
    if mask_array.shape[2] not in (1, base_array.shape[2]):
        raise ValueError("mask must be single-channel or match image channels")

    if mask_array.shape[2] == 1 and base_array.ndim == 3:
        mask_array = np.repeat(mask_array, base_array.shape[2], axis=2)

    blended = base_array * (1.0 - mask_array) + effect_array * mask_array
    return np.clip(blended, 0, 255).astype(np.uint8)


def wrap_positions(
    x: float | np.ndarray,
    y: float | np.ndarray,
    width: float,
    height: float,
    velocity_x: float = 0.0,
    velocity_y: float = 0.0,
    dt: float = 1.0,
) -> tuple[float | np.ndarray, float | np.ndarray]:
    """粒子越界后从对侧回绕，适合循环雪、尘埃和雨点。"""
    if width <= 0 or height <= 0:
        raise ValueError("width and height must be positive")
    wrapped_x = np.mod(np.asarray(x, dtype=np.float64) + float(velocity_x) * float(dt), float(width))
    wrapped_y = np.mod(np.asarray(y, dtype=np.float64) + float(velocity_y) * float(dt), float(height))
    if np.ndim(x) == 0:
        return float(wrapped_x), float(wrapped_y)
    return wrapped_x, wrapped_y


def mean_absolute_difference(left: np.ndarray, right: np.ndarray) -> float:
    """计算两张同形状灰度图的平均绝对差（MAD）。"""
    left_array = np.asarray(left, dtype=np.float32)
    right_array = np.asarray(right, dtype=np.float32)
    if left_array.shape != right_array.shape:
        raise ValueError("frames must have the same shape")
    if left_array.size == 0:
        return 0.0
    return float(np.mean(np.abs(left_array - right_array)))


def metrics_from_gray_frames(frames: np.ndarray) -> dict[str, Any]:
    """从 ``(frame_count, height, width)`` 的 uint8/float 灰度帧计算运动指标。"""
    frame_array = np.asarray(frames)
    if frame_array.ndim != 3:
        raise ValueError("frames must have shape (frame_count, height, width)")
    frame_count, height, width = frame_array.shape
    if frame_count == 0:
        raise ValueError("frames must contain at least one frame")

    adjacent_mads: list[float] = []
    for index in range(1, frame_count):
        adjacent_mads.append(mean_absolute_difference(frame_array[index - 1], frame_array[index]))

    mean_adjacent_mad = float(np.mean(adjacent_mads)) if adjacent_mads else 0.0
    max_adjacent_mad = float(np.max(adjacent_mads)) if adjacent_mads else 0.0
    p95_adjacent_mad = float(np.percentile(adjacent_mads, 95)) if adjacent_mads else 0.0
    first_last_mad = (
        mean_absolute_difference(frame_array[0], frame_array[-1])
        if frame_count >= 2
        else 0.0
    )
    closure_ratio = (
        float(first_last_mad / mean_adjacent_mad)
        if mean_adjacent_mad > 1e-6
        else None
    )

    brightness = frame_array.astype(np.float32, copy=False).mean(axis=(1, 2))
    brightness_mean = float(brightness.mean())
    brightness_first = float(brightness[0])
    brightness_last = float(brightness[-1])

    if frame_count < 2:
        boundary_status = "insufficient_frames"
    elif mean_adjacent_mad < 0.15:
        # 运动太轻时闭环比值会被分母放大，不能据此判断循环好坏。
        boundary_status = "very_low_motion"
    elif first_last_mad <= max(0.75, mean_adjacent_mad * 2.0):
        boundary_status = "boundary_close"
    else:
        boundary_status = "boundary_difference"

    return {
        "available": True,
        "decoded_frames": int(frame_count),
        "sample_width": int(width),
        "sample_height": int(height),
        "motion_mad_mean": round(mean_adjacent_mad, 6),
        "motion_mad_max": round(max_adjacent_mad, 6),
        "motion_mad_p95": round(p95_adjacent_mad, 6),
        "boundary_first_last_mad": round(first_last_mad, 6),
        "closure_ratio": None if closure_ratio is None else round(closure_ratio, 6),
        "brightness_mean": round(brightness_mean, 4),
        "brightness_first": round(brightness_first, 4),
        "brightness_last": round(brightness_last, 4),
        "brightness_drift_last_minus_first": round(brightness_last - brightness_first, 4),
        "advisory_boundary_status": boundary_status,
        "note": "MAD is a low-resolution pixel-change metric; it does not judge visual quality.",
    }


def qc_sample_size(resolution: dict[str, Any] | None) -> tuple[int, int]:
    """按成片比例选择低分辨率灰度采样尺寸，避免 4:3 被强行拉成 16:9。"""
    if not resolution:
        return _DEFAULT_SAMPLE_WIDTH, _DEFAULT_SAMPLE_HEIGHT
    width = int(resolution.get("width") or 1920)
    height = int(resolution.get("height") or 1080)
    sample_height = _DEFAULT_SAMPLE_HEIGHT
    sample_width = max(160, int(round(sample_height * width / max(1, height))))
    if sample_width % 2:
        sample_width += 1
    return sample_width, sample_height


def decode_gray_frames(
    video_path: str | Path,
    sample_width: int = _DEFAULT_SAMPLE_WIDTH,
    sample_height: int = _DEFAULT_SAMPLE_HEIGHT,
) -> np.ndarray:
    """用内置 FFmpeg 把成片缩放为灰度 rawvideo，避免全分辨率缓存。"""
    path = Path(video_path)
    if not path.is_file():
        raise FileNotFoundError(f"视频不存在：{path}")

    ffmpeg = ffmpeg_path()
    command = [
        ffmpeg,
        "-hide_banner",
        "-loglevel", "error",
        "-i", str(path),
        "-vf", f"scale={int(sample_width)}:{int(sample_height)}:flags=area",
        "-f", "rawvideo",
        "-pix_fmt", "gray",
        "-",
    ]
    result = subprocess.run(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=_CREATE_NO_WINDOW,
        check=False,
    )
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="ignore")[-2000:]
        raise RuntimeError(f"运动 QC 抽帧失败：{detail}")

    frame_size = int(sample_width) * int(sample_height)
    frame_count = len(result.stdout) // frame_size
    if frame_count <= 0:
        raise RuntimeError("运动 QC 未读到任何灰度帧")
    usable = result.stdout[: frame_count * frame_size]
    return np.frombuffer(usable, dtype=np.uint8).reshape(
        frame_count, int(sample_height), int(sample_width)
    )


def analyze_video(
    video_path: str | Path,
    sample_width: int = _DEFAULT_SAMPLE_WIDTH,
    sample_height: int = _DEFAULT_SAMPLE_HEIGHT,
) -> dict[str, Any]:
    """分析单个视频并返回可 JSON 序列化的运动 QC 报告。"""
    path = Path(video_path)
    frames = decode_gray_frames(path, sample_width, sample_height)
    report = metrics_from_gray_frames(frames)
    report["source_name"] = path.name
    report["file_size_bytes"] = int(path.stat().st_size)
    report["decoder"] = "ffmpeg-rawvideo-gray"
    return report


def analyze_video_safe(
    video_path: str | Path,
    sample_width: int = _DEFAULT_SAMPLE_WIDTH,
    sample_height: int = _DEFAULT_SAMPLE_HEIGHT,
) -> dict[str, Any]:
    """制作报告使用的非阻断包装：QC 异常不能覆盖已经通过的正式成片门禁。"""
    try:
        return analyze_video(video_path, sample_width, sample_height)
    except Exception as exc:  # noqa: BLE001 - 报告字段需要保留具体失败原因
        return {
            "available": False,
            "source_name": Path(video_path).name,
            "error": f"{type(exc).__name__}: {exc}",
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pic-Motion 本地视频运动闭环 QC")
    parser.add_argument("--video", required=True, help="待分析的 MP4 文件")
    parser.add_argument("--sample-width", type=int, default=_DEFAULT_SAMPLE_WIDTH)
    parser.add_argument("--sample-height", type=int, default=_DEFAULT_SAMPLE_HEIGHT)
    args = parser.parse_args(argv)

    try:
        report = analyze_video(args.video, args.sample_width, args.sample_height)
    except Exception as exc:  # noqa: BLE001 - CLI 需要可读错误退出
        print(f"运动 QC 失败：{exc}", file=__import__("sys").stderr)
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
