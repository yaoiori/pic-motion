# -*- coding: utf-8 -*-
"""壁纸输出路线与运行时类型的预留契约。

v0.5.0 只落地两条近期能力：

1. ``video``：现有图片动效化链路，输出 MP4 等预渲染视频；
2. ``native-slideshow``：调用 Windows 原生图片轮播，不生成视频。

WebGL、GLSL、鼠标视差、声音频谱、天气时间和可交互桌面组件属于实时桌面
渲染路线。这里先固定目录字段取值，避免未来把实时能力错误塞进 FFmpeg
预渲染参数；对应 runtime adapter、桌面宿主和权限处理在后续版本实现。
"""
from __future__ import annotations

RUNTIME_VIDEO = "video"
RUNTIME_WEBGL = "webgl"
RUNTIME_SHADER = "shader"
RUNTIME_INTERACTIVE = "interactive"

RUNTIME_KINDS = frozenset({
    RUNTIME_VIDEO,
    RUNTIME_WEBGL,
    RUNTIME_SHADER,
    RUNTIME_INTERACTIVE,
})

ROUTE_PRERENDERED_VIDEO = "prerendered-video-file"
ROUTE_NATIVE_SLIDESHOW = "native-image-slideshow"
ROUTE_REALTIME_DESKTOP = "realtime-desktop-runtime"

OUTPUT_ROUTES = frozenset({
    ROUTE_PRERENDERED_VIDEO,
    ROUTE_NATIVE_SLIDESHOW,
    ROUTE_REALTIME_DESKTOP,
})

# 当前版本真正可执行的效果运行时。其余类型仅用于架构预留，不能在 GUI 中
# 展示为已可用效果，直到存在对应 adapter、预览、制作门禁和测试。
SUPPORTED_EFFECT_RUNTIMES = frozenset({RUNTIME_VIDEO})
