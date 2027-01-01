# -*- coding: utf-8 -*-
"""Windows 子进程无控制台窗口兼容层。

GUI 正式入口通常由 pythonw.exe 启动，但历史效果脚本和第三方工具仍可能派生
ffmpeg/ffprobe/PowerShell 等控制台程序。统一在进程启动早期包装 subprocess.Popen，
避免制作过程中弹出 CMD 黑窗；调用方显式要求新控制台时不强制覆盖。
"""
from __future__ import annotations

import subprocess
import sys
from typing import Any

_INSTALLED = False
_CREATE_NO_WINDOW = 0x08000000
_CREATE_NEW_CONSOLE = 0x00000010
_STARTF_USESHOWWINDOW = 0x00000001
_SW_HIDE = 0


def install_windowless_subprocess() -> bool:
    """幂等安装全局 Popen 包装；非 Windows 平台直接返回。"""
    global _INSTALLED
    if _INSTALLED or sys.platform != "win32":
        return False

    original_popen = subprocess.Popen

    class WindowlessPopen(original_popen):  # type: ignore[misc,valid-type]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            creationflags = int(kwargs.get("creationflags", 0) or 0)
            if not (creationflags & _CREATE_NEW_CONSOLE):
                creationflags |= _CREATE_NO_WINDOW
            kwargs["creationflags"] = creationflags

            startupinfo = kwargs.get("startupinfo")
            if startupinfo is None:
                startupinfo = subprocess.STARTUPINFO()
                kwargs["startupinfo"] = startupinfo
            startupinfo.dwFlags |= _STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = _SW_HIDE

            super().__init__(*args, **kwargs)

    subprocess.Popen = WindowlessPopen  # type: ignore[assignment]
    _INSTALLED = True
    return True
