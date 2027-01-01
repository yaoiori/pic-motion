# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any

from .app_paths import history_file, settings_file

def default_output_dir() -> Path:
    """新用户和旧默认目录迁移后的成品根目录：系统真实桌面。"""
    if os.name == "nt":
        try:
            import ctypes

            buffer = ctypes.create_unicode_buffer(260)
            # CSIDL_DESKTOP：使用系统已知文件夹，兼容 OneDrive 重定向桌面。
            result = ctypes.windll.shell32.SHGetFolderPathW(None, 0x0000, None, 0, buffer)
            if result == 0 and buffer.value:
                desktop = Path(buffer.value)
                if desktop.is_dir():
                    return desktop
        except Exception:
            pass
    return Path.home() / "Desktop"


LEGACY_OUTPUT_DIR = Path.home() / "Videos" / "WallpaperMotionStudio"

DEFAULT_SETTINGS = {
    "output_dir": str(default_output_dir()),
    "resolution": "1080p",
    "autoplay_preview": True,
    "keep_temp_on_success": False,
    "language": "zh",
    "font_family": "auto",
}


def _atomic_write_json(path: Path, data: Any) -> None:
    """先写临时文件再替换，避免设置或历史在写入中途损坏。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    temp_path = Path(temp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, path)
    except Exception:
        try:
            temp_path.unlink(missing_ok=True)
        except Exception:
            pass
        raise


def load_settings() -> dict[str, Any]:
    path = settings_file()
    data = dict(DEFAULT_SETTINGS)
    if path.exists():
        try:
            data.update(json.loads(path.read_text(encoding="utf-8")))
        except Exception:
            # 损坏的设置不阻塞启动；保留默认值，下次保存时会覆盖坏文件。
            pass

    configured_output = str(data.get("output_dir", "") or "").strip()
    if not configured_output:
        data["output_dir"] = str(default_output_dir())
    else:
        try:
            configured_path = Path(configured_output).expanduser().resolve()
            legacy_path = LEGACY_OUTPUT_DIR.expanduser().resolve()
            if configured_path == legacy_path:
                data["output_dir"] = str(default_output_dir())
        except Exception:
            pass
    return data


def save_settings(settings: dict[str, Any]) -> None:
    _atomic_write_json(settings_file(), settings)


def load_history() -> list[dict[str, Any]]:
    path = history_file()
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def append_history(record: dict[str, Any]) -> None:
    items = load_history()
    record = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), **record}
    items.insert(0, record)
    _atomic_write_json(history_file(), items[:500])
