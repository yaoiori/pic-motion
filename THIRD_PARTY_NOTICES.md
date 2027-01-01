# 第三方组件与许可说明

Wallpaper Motion Studio v0.53 发布版内置以下运行组件。软件自有源码与项目制作素材由作者 yaoiori 按 MIT License 发布；第三方组件版权归各自权利人所有。

## 内置组件

| 组件 | 版本/来源 | 许可 |
| --- | --- | --- |
| FFmpeg / ffprobe | `N-126374-g089a48eb36-20260831`，官方 FFmpeg Windows 构建 | GNU GPL v3 或更高版本；该构建启用 `--enable-gpl --enable-version3`，并包含 x264、x265 等 GPL 组件 |
| Python | 3.13 运行时 | Python Software Foundation License |
| PySide6 / Qt for Python | 6.8.3 | LGPL v3（Qt 组件可能同时适用商业许可） |
| Qt Multimedia | 随 PySide6 分发 | LGPL v3 / Qt 商业许可 |
| NumPy | 2.5.5 | BSD 3-Clause License |
| Pillow | 13.0.0 | Historical Permission Notice and Disclaimer（HPND） |
| OpenCV Headless | 5.1.0.95 | Apache License 2.0；附带第三方组件许可 |
| 抖音美好体 / DouyinSans | 1.00，官方 `bytedance/fonts` 仓库 | SIL Open Font License 1.1；许可文本见 `assets/fonts/DouyinSans/OFL.txt` |
| PyInstaller | 6.22.3 | GPL v2 with special exception；用于生成可执行目录，不改变本软件自身源码许可 |

## FFmpeg 源码与许可

- FFmpeg 官网：<https://ffmpeg.org/>
- FFmpeg 源码：<https://git.ffmpeg.org/ffmpeg.git> 或 <https://github.com/FFmpeg/FFmpeg>
- 本包内 `ffmpeg.exe`、`ffprobe.exe` 的完整版本配置可通过以下命令查看：

```powershell
.\ffmpeg.exe -version
.\ffprobe.exe -version
```

如再分发本软件包，建议同时保留本文件、FFmpeg 许可文本以及与上述构建版本对应的源代码获取方式。FFmpeg 按“现状”提供，不附带任何明示或默示担保。

## 字体、图标与预览素材

- 应用图标由本项目为 Wallpaper Motion Studio 制作。
- `assets/fonts/DouyinSans/DouyinSansBold.ttf` 为抖音美好体 / DouyinSans，按 SIL Open Font License 1.1 随软件内置；版权与许可文本保留在同目录 `OFL.txt`。
- `assets/preview-proxy` 与 `assets/posters` 是根据用户已确认效果生成的软件预览代理和海报，仅用于软件内效果选择。
- 用户通过软件处理的原始图片保留在原位置；生成视频保存在用户选择的输出目录，报告、封面和日志保存在本机应用数据目录，不会随软件包上传。

## 反馈与联系

- GitHub：<https://github.com/yaoiori>
- 邮箱：77308456@qq.com
- 问题反馈：<https://github.com/yaoiori/pic-motion/issues/new/choose>
