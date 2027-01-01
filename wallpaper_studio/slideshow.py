# -*- coding: utf-8 -*-
"""Windows 原生桌面图片幻灯片整理与应用。

这里不生成视频：Windows 的幻灯片主题只轮播图片。模块负责把用户选择的图片
复制到稳定的应用数据目录，再通过随项目提供的 PowerShell/COM 脚本调用
``IDesktopWallpaper.SetSlideshow``。
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .app_paths import app_data_dir

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
WINDOWS_FILL_POSITION = 4
CREATE_NO_WINDOW = 0x08000000


@dataclass(frozen=True)
class SlideshowResult:
    folder: Path
    image_count: int
    interval_ms: int
    shuffle: bool


def slideshow_root() -> Path:
    path = app_data_dir() / "slideshows"
    path.mkdir(parents=True, exist_ok=True)
    return path


def is_supported_image(path: str | Path) -> bool:
    return Path(path).suffix.lower() in IMAGE_SUFFIXES


def _safe_stem(path: Path) -> str:
    stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", path.stem).strip(" ._")
    return stem[:72] or "image"


def dedupe_image_paths(paths: list[str | Path]) -> list[Path]:
    """保留用户选择顺序，并按规范化绝对路径去重。"""
    seen: set[str] = set()
    result: list[Path] = []
    for raw in paths:
        path = Path(raw)
        key = str(path.resolve(strict=False)).lower()
        if key in seen:
            continue
        seen.add(key)
        result.append(path)
    return result


def stage_images(paths: list[str | Path], target_dir: Path | None = None) -> tuple[Path, list[Path]]:
    """把选中图片复制到独立幻灯片目录，避免原目录增删文件影响轮播。"""
    images = [p for p in dedupe_image_paths(paths) if is_supported_image(p)]
    existing = [p for p in images if p.is_file()]
    if not existing:
        raise ValueError("请至少选择一张可读取的 JPG、PNG、WebP、BMP 或 TIFF 图片。")

    folder = target_dir or slideshow_root() / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True, exist_ok=True)

    copied: list[Path] = []
    used_names: set[str] = set()
    for index, source in enumerate(existing, start=1):
        suffix = source.suffix.lower()
        base_name = f"{index:04d}_{_safe_stem(source)}"
        name = f"{base_name}{suffix}"
        counter = 2
        while name.lower() in used_names:
            name = f"{base_name}_{counter}{suffix}"
            counter += 1
        used_names.add(name.lower())
        destination = folder / name
        shutil.copy2(source, destination)
        copied.append(destination)

    return folder, copied


def powershell_script_path() -> Path:
    return Path(__file__).resolve().parents[1] / "scripts" / "apply_windows_slideshow.ps1"


def build_apply_command(folder: Path, interval_ms: int, shuffle: bool) -> list[str]:
    if interval_ms < 1000:
        raise ValueError("幻灯片切换间隔不能小于 1 秒。")
    return [
        "powershell.exe",
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(powershell_script_path()),
        "-Folder",
        str(folder),
        "-TickMs",
        str(int(interval_ms)),
        "-Shuffle",
        "1" if shuffle else "0",
        "-Position",
        str(WINDOWS_FILL_POSITION),
    ]


def apply_windows_slideshow(
    folder: Path,
    interval_ms: int = 10000,
    shuffle: bool = True,
    *,
    runner=subprocess.run,
) -> SlideshowResult:
    """调用 Windows COM 设置幻灯片；runner 可在测试中替换。"""
    if sys.platform != "win32":
        raise RuntimeError("Windows 桌面幻灯片只能在 Windows 上应用。")

    folder = Path(folder)
    images = [p for p in folder.iterdir() if p.is_file() and is_supported_image(p)] if folder.is_dir() else []
    if not images:
        raise ValueError("幻灯片目录中没有可用图片。")

    script = powershell_script_path()
    if not script.is_file():
        raise FileNotFoundError(f"缺少幻灯片应用脚本：{script}")

    command = build_apply_command(folder, interval_ms, shuffle)
    run_kwargs = {
        "capture_output": True,
        "text": True,
        "errors": "replace",
        "timeout": 60,
        "check": False,
    }
    if sys.platform == "win32":
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = 0
        run_kwargs["startupinfo"] = startupinfo
        run_kwargs["creationflags"] = CREATE_NO_WINDOW

    completed = runner(command, **run_kwargs)
    returncode = getattr(completed, "returncode", 0)
    if returncode != 0:
        stderr = (getattr(completed, "stderr", "") or "").strip()
        stdout = (getattr(completed, "stdout", "") or "").strip()
        detail = stderr or stdout or f"PowerShell exited with code {returncode}"
        raise RuntimeError(detail)

    return SlideshowResult(
        folder=folder,
        image_count=len(images),
        interval_ms=int(interval_ms),
        shuffle=bool(shuffle),
    )


def create_and_apply_slideshow(
    paths: list[str | Path],
    interval_ms: int = 10000,
    shuffle: bool = True,
    *,
    runner=subprocess.run,
) -> SlideshowResult:
    folder, images = stage_images(paths)
    try:
        return apply_windows_slideshow(
            folder,
            interval_ms=interval_ms,
            shuffle=shuffle,
            runner=runner,
        )
    except Exception:
        # 复制目录是可重建的中间产物；失败时保留目录便于排查，不自动删除用户图片。
        raise
