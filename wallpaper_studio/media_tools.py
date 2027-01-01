from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path


def app_root() -> Path:
    """返回源码运行或 PyInstaller 运行时的资源根目录。"""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent


def _executable_name(name: str) -> str:
    return f"{name}.exe" if os.name == "nt" else name


def _candidate_bin(name: str) -> Path | None:
    exe_name = _executable_name(name)
    candidates = [
        app_root() / "bin" / exe_name,
        Path(sys.executable).parent / "bin" / exe_name,
        # PyInstaller 6 onedir 的资源目录通常是 _internal；保留该回退以兼容不同打包布局。
        Path(sys.executable).parent / "_internal" / "bin" / exe_name,
    ]
    for path in candidates:
        if path.exists() and path.is_file():
            return path
    found = shutil.which(name)
    return Path(found) if found else None


def ffmpeg_path() -> str:
    exe_name = _executable_name("ffmpeg")
    path = _candidate_bin("ffmpeg")
    if path is None:
        raise RuntimeError(f"未找到 {exe_name}。请把 {exe_name} 放到软件 bin 目录，或加入系统 PATH。")
    return str(path)


def ffprobe_path() -> str:
    exe_name = _executable_name("ffprobe")
    path = _candidate_bin("ffprobe")
    if path is None:
        raise RuntimeError(f"未找到 {exe_name}。请把 {exe_name} 放到软件 bin 目录，或加入系统 PATH。")
    return str(path)


def binary_signature(path: str | Path) -> dict[str, int]:
    """返回可用于判断内置 FFmpeg/FFprobe 文件是否变化的轻量签名。"""
    stat = Path(path).stat()
    return {"size": int(stat.st_size), "mtime_ns": int(stat.st_mtime_ns)}
