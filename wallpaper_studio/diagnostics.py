# -*- coding: utf-8 -*-
from __future__ import annotations

import faulthandler
import json
import os
import platform
import shutil
import subprocess
import sys
import threading
import time
import traceback
import zipfile
from pathlib import Path

from .app_paths import app_data_dir, logs_dir
from .catalog import EMAIL, REPO_URL, VERSION
from .media_tools import ffmpeg_path, ffprobe_path

CREATE_NO_WINDOW = 0x08000000 | 0x00000200


def _sanitize(text: str) -> str:
    """导出前尽量去掉当前用户目录，保留盘符和其余排查信息。"""
    if not isinstance(text, str):
        text = str(text)
    home = str(Path.home())
    replacements = {
        home: "%USERPROFILE%",
        home.replace("\\", "/"): "%USERPROFILE%",
        home.lower(): "%USERPROFILE%",
    }
    for source, target in replacements.items():
        if source:
            text = text.replace(source, target)
    return text


def install_crash_logging() -> Path:
    log_path = logs_dir() / f"crash-{time.strftime('%Y%m%d-%H%M%S')}.log"
    stream = open(log_path, "a", encoding="utf-8", buffering=1)
    faulthandler.enable(stream)

    def write_exception(title: str, exc_type, exc, tb) -> None:
        stream.write(f"\n===== {title} {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n")
        traceback.print_exception(exc_type, exc, tb, file=stream)
        stream.flush()

    def handle_excepthook(exc_type, exc, tb) -> None:
        # 异常只写日志，不在制作或启动过程中额外弹出模态窗口。
        write_exception("未处理异常", exc_type, exc, tb)
        sys.__excepthook__(exc_type, exc, tb)

    def handle_thread_exception(args: threading.ExceptHookArgs) -> None:
        write_exception(
            f"线程异常：{args.thread.name if args.thread else 'unknown'}",
            args.exc_type,
            args.exc_value,
            args.exc_traceback,
        )

    sys.excepthook = handle_excepthook
    threading.excepthook = handle_thread_exception
    return log_path


def _run_text(command: list[str], timeout: int = 8) -> str:
    try:
        result = subprocess.run(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=CREATE_NO_WINDOW,
            check=False,
        )
        return (result.stdout or "").strip()
    except Exception as exc:
        return f"命令执行失败：{type(exc).__name__}: {exc}"


def _qt_version() -> str | None:
    try:
        from PySide6.QtCore import qVersion

        return qVersion()
    except Exception:
        return None


def _windows_gpu_text() -> str:
    if os.name != "nt":
        return "非 Windows 系统，未采集 Win32 显卡信息。"
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    if not powershell:
        return "未找到 PowerShell，无法通过 Win32 接口采集显卡名称。"
    command = [
        powershell,
        "-NoProfile",
        "-NonInteractive",
        "-Command",
        "Get-CimInstance Win32_VideoController | "
        "Select-Object Name,DriverVersion,VideoProcessor,AdapterCompatibility | "
        "ConvertTo-Json -Compress",
    ]
    return _run_text(command, timeout=8)


def _nvidia_smi_text() -> str:
    nvidia_smi = shutil.which("nvidia-smi")
    if not nvidia_smi:
        return "未找到 nvidia-smi；AMD/Intel 显卡或未安装 NVIDIA 驱动时属于正常情况。"
    return _run_text(
        [nvidia_smi, "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader"],
        timeout=6,
    )


def _ffmpeg_encoder_lines(ffmpeg_exe: str) -> list[str]:
    output = _run_text([ffmpeg_exe, "-hide_banner", "-encoders"], timeout=8)
    wanted = ("hevc_nvenc", "libx265", "h264_nvenc", "libx264")
    lines = [line.strip() for line in output.splitlines() if any(name in line for name in wanted)]
    if lines:
        return lines
    return [output[-3000:]] if output else ["未获取到 FFmpeg 编码器列表。"]


def collect_compatibility_info() -> dict:
    """采集用于排障的系统、显卡和编码器信息；不做联网上传。"""
    windows_version = sys.getwindowsversion() if os.name == "nt" else None
    ffmpeg_exe: str | None = None
    ffprobe_exe: str | None = None
    ffmpeg_version = ""
    encoder_lines: list[str] = []
    ffmpeg_error = ""

    try:
        ffmpeg_exe = ffmpeg_path()
        version_output = _run_text([ffmpeg_exe, "-version"], timeout=6)
        ffmpeg_version = version_output.splitlines()[0] if version_output else ""
        encoder_lines = _ffmpeg_encoder_lines(ffmpeg_exe)
    except Exception as exc:
        ffmpeg_error = f"FFmpeg 不可用：{type(exc).__name__}: {exc}"

    try:
        ffprobe_exe = ffprobe_path()
    except Exception as exc:
        ffprobe_exe = f"ffprobe 不可用：{type(exc).__name__}: {exc}"

    gpu_windows = _windows_gpu_text()
    gpu_nvidia = _nvidia_smi_text()
    return {
        "qt_version": _qt_version(),
        "ffmpeg_path": ffmpeg_exe,
        "ffprobe_path": ffprobe_exe,
        "ffmpeg_version": ffmpeg_version,
        "ffmpeg_error": ffmpeg_error,
        "ffmpeg_encoders": encoder_lines,
        "gpu_windows": gpu_windows,
        "gpu_nvidia": gpu_nvidia,
        "windows_support_note": (
            "Qt 6.8 官方桌面支持 Windows 10 1809+ x64 与 Windows 11；"
            "NVIDIA NVENC 需受支持显卡和匹配驱动，不可用时软件应回退 libx265 CPU 编码。"
        ),
    }


def format_compatibility_report(info: dict) -> str:
    lines = [
        "图片动效 pic-motion 兼容性诊断",
        "=" * 36,
        f"Qt 版本：{info.get('qt_version') or '未获取'}",
        f"FFmpeg：{info.get('ffmpeg_version') or info.get('ffmpeg_error') or '未获取'}",
        f"FFmpeg 路径：{info.get('ffmpeg_path') or '未获取'}",
        f"FFprobe 路径：{info.get('ffprobe_path') or '未获取'}",
        "",
        "相关编码器：",
        *[f"  {line}" for line in info.get("ffmpeg_encoders", [])],
        "",
        "Windows 显卡信息：",
        info.get("gpu_windows") or "未获取",
        "",
        "NVIDIA 驱动信息：",
        info.get("gpu_nvidia") or "未获取",
        "",
        info.get("windows_support_note") or "",
    ]
    return "\n".join(lines)


def export_diagnostic_bundle(dest: str | Path) -> Path:
    dest_path = Path(dest)
    dest_path.parent.mkdir(parents=True, exist_ok=True)

    windows_version = sys.getwindowsversion() if os.name == "nt" else None
    compatibility = collect_compatibility_info()
    app_info = {
        "app": "Pic-Motion",
        "version": VERSION,
        "exported_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "python": sys.version,
        "platform": platform.platform(),
        "machine": platform.machine(),
        "windows_version": (
            f"{windows_version.major}.{windows_version.minor}.{windows_version.build}"
            if windows_version
            else None
        ),
        "frozen": bool(getattr(sys, "frozen", False)),
        "executable_name": Path(sys.executable).name,
        "app_data_dir": _sanitize(str(app_data_dir())),
        "author": "https://github.com/yaoiori",
        "email": EMAIL,
        "repo": REPO_URL,
    }
    app_info.update(compatibility)

    with zipfile.ZipFile(dest_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        archive.writestr(
            "app_info.json",
            _sanitize(json.dumps(app_info, ensure_ascii=False, indent=2)),
        )
        archive.writestr(
            "compatibility-report.txt",
            _sanitize(format_compatibility_report(compatibility)),
        )

        for filename in ("settings.json", "history.json"):
            source = app_data_dir() / filename
            if source.exists() and source.is_file():
                archive.writestr(
                    f"data/{filename}",
                    _sanitize(source.read_text(encoding="utf-8", errors="replace")),
                )

        for log_path in sorted(logs_dir().glob("*.log")):
            if not log_path.is_file():
                continue
            if log_path.name.startswith(("latest-", "crash-", "app.")):
                archive.writestr(
                    f"logs/{log_path.name}",
                    _sanitize(log_path.read_text(encoding="utf-8", errors="replace")),
                )

        try:
            ffmpeg_exe = ffmpeg_path()
            ffmpeg_version = _run_text([ffmpeg_exe, "-version"], timeout=6)
            archive.writestr(
                "ffmpeg-version.txt",
                _sanitize(ffmpeg_version[:6000] or "未获取到版本输出。"),
            )
        except Exception as exc:
            archive.writestr(
                "ffmpeg-version.txt",
                f"未检测到可用的内置 FFmpeg：{_sanitize(str(exc))}\n",
            )

    return dest_path
