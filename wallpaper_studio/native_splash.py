# -*- coding: utf-8 -*-
"""Windows 原生启动画面。

Qt 在首次文字布局时会初始化 Windows 字体数据库；本机字体较多时，这一步可能
需要数秒。这里在导入 PySide6 之前先用纯 Win32 窗口显示预渲染 BMP，让用户
立刻看到启动反馈。该模块只使用标准库 ctypes，失败时静默降级为无启动画面。
"""
from __future__ import annotations

import ctypes
import sys
import threading
from ctypes import wintypes
from pathlib import Path

from .media_tools import app_root

WM_CLOSE = 0x0010
WM_DESTROY = 0x0002
WM_ERASEBKGND = 0x0014
WM_PAINT = 0x000F

WS_POPUP = 0x80000000
WS_VISIBLE = 0x10000000
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000

SW_SHOWNOACTIVATE = 4
SW_RESTORE = 9
SM_CXSCREEN = 0
SM_CYSCREEN = 1
SPI_GETWORKAREA = 0x0030

IMAGE_BITMAP = 0
IMAGE_ICON = 1
LR_LOADFROMFILE = 0x00000010
LR_CREATEDIBSECTION = 0x00002000
SRCCOPY = 0x00CC0020
HALFTONE = 4
DI_NORMAL = 0x0003
COLOR_WINDOW = 5
IDC_ARROW = 32512
ERROR_CLASS_ALREADY_EXISTS = 1410


class _WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT),
        ("lpfnWndProc", ctypes.c_void_p),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
    ]


class _PAINTSTRUCT(ctypes.Structure):
    _fields_ = [
        ("hdc", wintypes.HDC),
        ("fErase", wintypes.BOOL),
        ("rcPaint", wintypes.RECT),
        ("fRestore", wintypes.BOOL),
        ("fIncUpdate", wintypes.BOOL),
        ("rgbReserved", wintypes.BYTE * 32),
    ]


class _BITMAP(ctypes.Structure):
    _fields_ = [
        ("bmType", wintypes.LONG),
        ("bmWidth", wintypes.LONG),
        ("bmHeight", wintypes.LONG),
        ("bmWidthBytes", wintypes.LONG),
        ("bmPlanes", wintypes.WORD),
        ("bmBitsPixel", wintypes.WORD),
        ("bmBits", ctypes.c_void_p),
    ]


_WNDPROC = ctypes.WINFUNCTYPE(
    ctypes.c_ssize_t,
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
)


def _configure_prototypes(user32, gdi32) -> None:
    user32.RegisterClassW.argtypes = [ctypes.POINTER(_WNDCLASSW)]
    user32.RegisterClassW.restype = wintypes.ATOM

    user32.CreateWindowExW.argtypes = [
        wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
    ]
    user32.CreateWindowExW.restype = wintypes.HWND

    user32.DefWindowProcW.argtypes = [
        wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
    ]
    user32.DefWindowProcW.restype = ctypes.c_ssize_t
    user32.PostMessageW.argtypes = [
        wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
    ]
    user32.PostMessageW.restype = wintypes.BOOL
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.ShowWindow.restype = wintypes.BOOL
    user32.UpdateWindow.argtypes = [wintypes.HWND]
    user32.UpdateWindow.restype = wintypes.BOOL
    user32.GetMessageW.argtypes = [
        ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT
    ]
    user32.GetMessageW.restype = wintypes.BOOL
    user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user32.DispatchMessageW.restype = ctypes.c_ssize_t
    user32.BeginPaint.argtypes = [wintypes.HWND, ctypes.POINTER(_PAINTSTRUCT)]
    user32.BeginPaint.restype = wintypes.HDC
    user32.EndPaint.argtypes = [wintypes.HWND, ctypes.POINTER(_PAINTSTRUCT)]
    user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.FillRect.argtypes = [wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.HBRUSH]
    user32.FillRect.restype = ctypes.c_int
    user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    user32.GetSystemMetrics.restype = ctypes.c_int
    user32.SystemParametersInfoW.argtypes = [
        wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT
    ]
    user32.SystemParametersInfoW.restype = wintypes.BOOL
    user32.LoadImageW.argtypes = [
        wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
        ctypes.c_int, ctypes.c_int, wintypes.UINT,
    ]
    user32.LoadImageW.restype = wintypes.HANDLE
    user32.LoadIconW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR]
    user32.LoadIconW.restype = wintypes.HICON
    user32.LoadCursorW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR]
    user32.LoadCursorW.restype = wintypes.HANDLE
    user32.DrawIconEx.argtypes = [
        wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.HICON,
        ctypes.c_int, ctypes.c_int, wintypes.UINT, wintypes.HBRUSH, wintypes.UINT,
    ]
    user32.DrawIconEx.restype = wintypes.BOOL
    user32.DestroyWindow.argtypes = [wintypes.HWND]
    user32.DestroyWindow.restype = wintypes.BOOL

    gdi32.GetStockObject.argtypes = [ctypes.c_int]
    gdi32.GetStockObject.restype = wintypes.HGDIOBJ
    gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
    gdi32.CreateCompatibleDC.restype = wintypes.HDC
    gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    gdi32.SelectObject.restype = wintypes.HGDIOBJ
    gdi32.DeleteDC.argtypes = [wintypes.HDC]
    gdi32.DeleteDC.restype = wintypes.BOOL
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi32.DeleteObject.restype = wintypes.BOOL
    gdi32.SetStretchBltMode.argtypes = [wintypes.HDC, ctypes.c_int]
    gdi32.SetStretchBltMode.restype = ctypes.c_int
    gdi32.SetBrushOrgEx.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
    gdi32.SetBrushOrgEx.restype = wintypes.BOOL
    gdi32.StretchBlt.argtypes = [
        wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.DWORD,
    ]
    gdi32.StretchBlt.restype = wintypes.BOOL
    gdi32.GetObjectW.argtypes = [wintypes.HGDIOBJ, ctypes.c_int, ctypes.c_void_p]
    gdi32.GetObjectW.restype = ctypes.c_int


class NativeSplash:
    def __init__(self, image_path: Path, icon_path: Path):
        self._image_path = image_path
        self._icon_path = icon_path
        self._ready = threading.Event()
        self._thread: threading.Thread | None = None
        self._hwnd: wintypes.HWND | None = None
        self._wnd_proc: _WNDPROC | None = None
        self._bitmap: wintypes.HBITMAP | None = None
        self._bitmap_size = (0, 0)
        self._icon: wintypes.HICON | None = None
        self._brush: wintypes.HBRUSH | None = None
        self._user32 = None
        self._gdi32 = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="wms-native-splash", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=2.0)

    def close(self) -> None:
        hwnd = self._hwnd
        if hwnd and self._user32 is not None:
            try:
                self._user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
            except Exception:
                pass
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.0)

    def _run(self) -> None:
        user32 = None
        gdi32 = None
        try:
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
            _configure_prototypes(user32, gdi32)
            self._user32 = user32
            self._gdi32 = gdi32

            try:
                if not user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
                    user32.SetProcessDPIAware()
            except (AttributeError, OSError):
                try:
                    user32.SetProcessDPIAware()
                except Exception:
                    pass

            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
            kernel32.GetModuleHandleW.restype = wintypes.HMODULE
            hinst = kernel32.GetModuleHandleW(None)
            self._brush = gdi32.GetStockObject(COLOR_WINDOW + 1)
            self._wnd_proc = _WNDPROC(self._wnd_proc_impl)
            arrow = ctypes.cast(IDC_ARROW, wintypes.LPCWSTR)

            wnd_class = _WNDCLASSW()
            wnd_class.lpfnWndProc = ctypes.cast(self._wnd_proc, ctypes.c_void_p).value
            wnd_class.hInstance = hinst
            wnd_class.hIcon = user32.LoadIconW(None, arrow)
            wnd_class.hCursor = user32.LoadCursorW(None, arrow)
            wnd_class.hbrBackground = self._brush
            wnd_class.lpszClassName = "WallpaperMotionNativeSplash"
            atom = user32.RegisterClassW(ctypes.byref(wnd_class))
            if not atom and ctypes.get_last_error() != ERROR_CLASS_ALREADY_EXISTS:
                raise ctypes.WinError(ctypes.get_last_error())

            self._load_assets(user32, gdi32)

            dpi = 96
            try:
                dpi = int(user32.GetDpiForSystem())
            except AttributeError:
                pass
            scale = max(1.0, min(2.5, dpi / 96.0))
            width = int(480 * scale)
            height = int(270 * scale)

            work = wintypes.RECT()
            if not user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(work), 0):
                work.left = 0
                work.top = 0
                work.right = user32.GetSystemMetrics(SM_CXSCREEN)
                work.bottom = user32.GetSystemMetrics(SM_CYSCREEN)
            x = work.left + max(0, ((work.right - work.left) - width) // 2)
            y = work.top + max(0, ((work.bottom - work.top) - height) // 2)

            hwnd = user32.CreateWindowExW(
                WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
                wnd_class.lpszClassName,
                "Pic-Motion",
                WS_POPUP | WS_VISIBLE,
                x, y, width, height,
                None, None, hinst, None,
            )
            if not hwnd:
                raise ctypes.WinError(ctypes.get_last_error())
            self._hwnd = hwnd
            user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
            user32.UpdateWindow(hwnd)
            self._ready.set()

            message = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(message))
                user32.DispatchMessageW(ctypes.byref(message))
        except Exception:
            self._ready.set()
        finally:
            self._cleanup(gdi32)

    def _load_assets(self, user32, gdi32) -> None:
        if self._image_path.is_file():
            bitmap = user32.LoadImageW(
                None, str(self._image_path), IMAGE_BITMAP, 0, 0,
                LR_LOADFROMFILE | LR_CREATEDIBSECTION,
            )
            if bitmap:
                self._bitmap = bitmap
                info = _BITMAP()
                if gdi32.GetObjectW(bitmap, ctypes.sizeof(info), ctypes.byref(info)):
                    self._bitmap_size = (info.bmWidth, info.bmHeight)
        if not self._bitmap and self._icon_path.is_file():
            self._icon = user32.LoadImageW(
                None, str(self._icon_path), IMAGE_ICON, 0, 0, LR_LOADFROMFILE
            )

    def _wnd_proc_impl(self, hwnd, message, wparam, lparam):
        user32 = self._user32
        gdi32 = self._gdi32
        if message == WM_ERASEBKGND:
            return 1
        if message == WM_PAINT:
            paint = _PAINTSTRUCT()
            hdc = user32.BeginPaint(hwnd, ctypes.byref(paint))
            rect = wintypes.RECT()
            user32.GetClientRect(hwnd, ctypes.byref(rect))
            if self._bitmap:
                mem_dc = gdi32.CreateCompatibleDC(hdc)
                old_bitmap = gdi32.SelectObject(mem_dc, self._bitmap)
                gdi32.SetStretchBltMode(hdc, HALFTONE)
                gdi32.SetBrushOrgEx(hdc, 0, 0, None)
                src_w, src_h = self._bitmap_size or (960, 540)
                gdi32.StretchBlt(
                    hdc, 0, 0, rect.right, rect.bottom,
                    mem_dc, 0, 0, src_w, src_h, SRCCOPY,
                )
                gdi32.SelectObject(mem_dc, old_bitmap)
                gdi32.DeleteDC(mem_dc)
            else:
                user32.FillRect(hdc, ctypes.byref(rect), self._brush)
                if self._icon:
                    icon_size = min(132, rect.right, rect.bottom)
                    x = (rect.right - icon_size) // 2
                    y = (rect.bottom - icon_size) // 2
                    user32.DrawIconEx(
                        hdc, x, y, self._icon, icon_size, icon_size, 0, None, DI_NORMAL
                    )
            user32.EndPaint(hwnd, ctypes.byref(paint))
            return 0
        if message == WM_CLOSE:
            user32.DestroyWindow(hwnd)
            return 0
        if message == WM_DESTROY:
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, message, wparam, lparam)

    def _cleanup(self, gdi32) -> None:
        if gdi32 is None:
            return
        if self._bitmap:
            gdi32.DeleteObject(self._bitmap)
            self._bitmap = None
        if self._icon:
            gdi32.DeleteObject(self._icon)
            self._icon = None
        if self._brush:
            gdi32.DeleteObject(self._brush)
            self._brush = None


def bring_window_to_front(hwnd: int | None) -> bool:
    """在 Windows 上把主窗口恢复并提到前台；失败时交给 Qt 常规激活逻辑。"""
    if sys.platform != "win32" or not hwnd:
        return False
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.ShowWindow.restype = wintypes.BOOL
        user32.BringWindowToTop.argtypes = [wintypes.HWND]
        user32.BringWindowToTop.restype = wintypes.BOOL
        user32.SetForegroundWindow.argtypes = [wintypes.HWND]
        user32.SetForegroundWindow.restype = wintypes.BOOL

        user32.ShowWindow(wintypes.HWND(hwnd), SW_RESTORE)
        user32.BringWindowToTop(wintypes.HWND(hwnd))
        return bool(user32.SetForegroundWindow(wintypes.HWND(hwnd)))
    except Exception:
        return False


def show_splash() -> NativeSplash | None:
    """显示启动画面；非 Windows 或资源缺失时返回 None。"""
    if sys.platform != "win32":
        return None
    try:
        root = app_root()
        splash = NativeSplash(root / "assets" / "splash.bmp", root / "assets" / "app-icon.ico")
        splash.start()
        return splash
    except Exception:
        return None
