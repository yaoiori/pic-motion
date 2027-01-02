# bin

源码仓库不直接提交 `ffmpeg.exe` 和 `ffprobe.exe`：两个文件均超过 GitHub 单文件 100 MB 限制，且 FFmpeg 为第三方 GPL 组件。

从源码运行前，请将 Windows x64 版 FFmpeg 与 ffprobe 放到本目录：

- `ffmpeg.exe`
- `ffprobe.exe`

v0.53 Release 便携版已内置对应运行文件；旧安装包仅作为历史文件保留在 Release 中。当前发布包使用的版本为：

- FFmpeg / ffprobe：`N-126374-g089a48eb36-20260831`
- 构建配置启用 `--enable-gpl --enable-version3`，并包含 x264、x265 等 GPL 组件

更多许可与源码获取说明见 [`../THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md)。
