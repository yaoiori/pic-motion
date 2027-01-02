<p align="center">
  <img src="assets/app-icon.png" width="92" alt="图片动效 pic-motion 图标">
</p>

<p align="center">
  <img alt="Version v0.53" src="https://img.shields.io/badge/Version-v0.53-1F6FEB?style=flat-square">
  <img alt="Windows 10/11 x64" src="https://img.shields.io/badge/Windows-10%2F11%20x64-0078D4?style=flat-square&logo=windows&logoColor=white">
  <img alt="Local processing" src="https://img.shields.io/badge/Processing-Local-success?style=flat-square">
</p>

# 图片动效 pic-motion · 桌面版

**选一张图片，挑一个效果，先预览，再导出动态壁纸视频。**

把照片或截图拖进 pic-motion，选择动效、清晰度和画面比例；软件会在本机完成效果预览、多图队列和 MP4 渲染，不覆盖源图，也不上传图片素材。

[下载最新版](https://github.com/yaoiori/pic-motion/releases/latest) · [使用说明](#使用) · [反馈问题](https://github.com/yaoiori/pic-motion/issues/new/choose)

![pic-motion 首页界面：选择图片、设置输出目录、清晰度与比例，并进入效果分类](assets/readme/screen-home.png)

*首页界面：选择图片并确认输出设置，随后进入效果分类预览。*

## What pic-motion does

把静态图片预览并渲染成动态壁纸 MP4，内置 25 款效果，它是一款轻量化、无硬件配置要求的简单便携图片壁纸制作工具，由 Python + PySide6 / Qt + Pillow 等组成，本地化程序生成。

[Agent skills版本点击这里](https://github.com/yaoiori/pic-motion-agent)

## 下载

前往 [GitHub Releases](https://github.com/yaoiori/pic-motion/releases/latest) 下载 Windows x64 版本：

- **安装版**：运行 `WallpaperMotionStudio-Setup-0.53.exe`，按向导安装。
- **便携版**：解压 `WallpaperMotionStudio-v0.53-portable-win64.zip`，运行文件夹内的 `WallpaperMotionStudio.exe`。

便携版必须保留完整文件夹，不能只复制 EXE。当前安装包未做代码签名；如出现 SmartScreen 提示，可选择“更多信息 → 仍要运行”。

## 使用

1. 选择、拖入图片，或直接按 `Ctrl + V` 粘贴。
2. 选择效果、清晰度和画面比例，先播放预览。
3. 点击“开始制作”；多张图片可加入批量队列。

成品为 MP4 视频，保存在你选择的输出目录。软件不覆盖源图，也不会自动修改 Windows 桌面壁纸。

## 效果预览

当前包含 **25 款效果、7 个分类**，支持 `1080p / 720p` 和 `16:9 / 4:3` 横版输出。

| 晨光金瓣花瓣 | 人物微动加强 |
| --- | --- |
| ![晨光金瓣花瓣](assets/readme/effect-dawn-petals.jpg) | ![人物微动加强](assets/readme/effect-moonlight-wave.jpg) |
| **星河流萤极光** | **流体波纹色散** |
| ![星河流萤极光](assets/readme/effect-galaxy-firefly.jpg) | ![流体波纹色散](assets/readme/effect-stone-arch-flow.jpg) |

## 功能

- 单图制作与多图顺序批量队列。
- 效果预览、暂停 / 继续、随机效果。
- 队列进度、ETA、暂停、继续、取消、重试和失败原因。
- 简体中文、English、繁體中文界面。
- 图片和视频只在本机处理，不上传用户素材。
- 任务报告、封面、参数和日志保存在本机应用数据目录。

复杂粒子和多效果串联会增加渲染时间；预览视频是轻量代理，正式制作会执行完整渲染。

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

作者主页：<https://github.com/yaoiori>  
反馈邮箱：77308456@qq.com
