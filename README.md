<p align="center">
  <img src="assets/app-icon.png" width="92" alt="图片动效 pic-motion 图标">
</p>

<p align="center">
  <img alt="Version v0.53" src="https://img.shields.io/badge/Version-v0.53-1F6FEB?style=flat-square">
  <img alt="Windows 10/11 x64" src="https://img.shields.io/badge/Windows-10%2F11%20x64-0078D4?style=flat-square&logo=windows&logoColor=white">
  <img alt="Local processing" src="https://img.shields.io/badge/Processing-Local-success?style=flat-square">
</p>

<div align="center">

# 图片动效 pic-motion · 桌面版

![pic-motion 首页界面：选择图片、设置输出目录、清晰度与比例，并进入效果分类](assets/readme/screen-home.png)

</div>

## What pic-motion does

把静态图片渲染成视频，内置 25 款效果，它是一款轻量化、无硬件配置要求的简单便携图片壁纸制作工具，由 Python + PySide6 / Qt + Pillow 等组成，本地化程序生成。

[Agent skills版本点击这里](https://github.com/yaoiori/pic-motion-agent)

## 效果展示

当前包含 **25 款效果、7 个分类**，支持 `1080p / 720p` 和 `16:9 / 4:3` 横版输出。

**三层视差景深漂移版**

https://github.com/user-attachments/assets/c1ed6de4-2b30-47f2-94ba-71a3020d5809

[备用链接1](https://cdn.jsdmirror.com/gh/yaoiori/pic-motion@main/assets/preview-proxy/parallax-depth-c.mp4)

**晨光金瓣花瓣**

https://github.com/user-attachments/assets/a48f319a-4840-4c82-bcda-296ac3b823e7

[备用链接1](https://cdn.jsdmirror.com/gh/yaoiori/pic-motion@main/assets/preview-proxy/mist-dawn-03.mp4)

**游丝弧带层次扫光**

https://github.com/user-attachments/assets/bf48c49d-25db-47ab-b285-280d46d0f317

[备用链接1](https://cdn.jsdmirror.com/gh/yaoiori/pic-motion@main/assets/preview-proxy/wisp-arc-ribbon-60.mp4)

## 下载&安装

前往 [GitHub Releases](https://github.com/yaoiori/pic-motion/releases/latest) 下载 Windows x64 版本：

- **便携版**：解压 `WallpaperMotionStudio-v0.53-portable-win64.zip`，运行文件夹内的 `WallpaperMotionStudio.exe`。
- [备用下载地址1（GitHub 加速）](https://gh-proxy.com/https://github.com/yaoiori/pic-motion/releases/download/v0.53/WallpaperMotionStudio-v0.53-portable-win64.zip)
- [备用下载地址2（GitHub 加速）](https://ghproxy.net/https://github.com/yaoiori/pic-motion/releases/download/v0.53/WallpaperMotionStudio-v0.53-portable-win64.zip)
- **SHA256**：`a3a5c7a6ee4ca5ddd9a92119365b1591e44b0d4e9ae3b1355cc4aa51e05cafb3`；PowerShell 校验：`Get-FileHash .\WallpaperMotionStudio-v0.53-portable-win64.zip -Algorithm SHA256`

便携版保留完整文件夹，不能只复制 EXE。

## 让 Agent 安装

把下面这句话发给支持联网和本机操作的 Agent：

```text
从 GitHub 拉取 pic-motion 项目，按 README 下载便携版并安装。
```

## 使用

1. 选择、拖入图片，或直接按 `Ctrl + V` 粘贴。
2. 选择效果、清晰度和画面比例，先播放预览。
3. 点击“开始制作”；多张图片可加入批量队列。

成品为 MP4 视频，保存在你选择的输出目录。软件不覆盖源图，也不会自动修改 Windows 桌面壁纸。

## 功能

- 25 款效果，支持预览、随机选择和多图批量制作。
- 图片和视频全程本机处理，不上传素材。

## 从源码运行

需要 Windows 10/11 x64 和 Python 3.10+：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

## 隐私与许可

软件只在本机处理图片和视频。软件自有源码与项目制作素材按 [MIT License](LICENSE) 发布；内置 FFmpeg/FFprobe、PySide6/Qt、NumPy、Pillow、OpenCV、抖音美好体等第三方组件遵循各自许可，详见 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)。

源码仓库不提交超过 GitHub 单文件限制的 FFmpeg/ffprobe 二进制；从源码运行前请按 [`bin/README.md`](bin/README.md) 放置，或直接使用 Release 中的完整包。
