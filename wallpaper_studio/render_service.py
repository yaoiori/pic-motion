"""早期 preset/独立引擎开发预览渲染服务。

GUI 与 CLI 的正式渲染任务统一走 ``legacy_worker.run_job``，以复用无音轨、
NVENC/x265 回退和最终 ffprobe 门禁。本模块仅保留给早期 preset 与独立引擎
开发调试；编码参数也必须遵守同一套无音轨与编码器回退口径，避免遗留分叉。
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable

import numpy as np
from PIL import Image, ImageDraw, ImageFilter  # noqa: F401  # 动态引擎会使用，显式导入以保证打包收集

from .legacy_worker import NO_WINDOW, resolve_encoder_availability
from .media_tools import app_root, ffprobe_path, ffmpeg_path
from .presets import get_preset
from .windowless import install_windowless_subprocess

install_windowless_subprocess()

LogFn = Callable[[str], None]
ProgressFn = Callable[[int, str], None]

ENGINE_DIR = app_root() / "wallpaper_studio" / "engines"

# 帧保存钩子：只统计当前渲染任务的 PNG 帧，避免统计其它图片保存。
_ACTIVE_FRAME_DIR: Path | None = None
_FRAME_COUNT = 0
_FRAME_HOOK: Callable[[int], None] | None = None
_ORIGINAL_IMAGE_SAVE = Image.Image.save


def _patched_image_save(self, fp, *args, **kwargs):
    global _FRAME_COUNT
    if _ACTIVE_FRAME_DIR is not None:
        try:
            save_path = Path(fp)
            if save_path.suffix.lower() == ".png" and save_path.parent == _ACTIVE_FRAME_DIR:
                _FRAME_COUNT += 1
                if _FRAME_HOOK is not None:
                    _FRAME_HOOK(_FRAME_COUNT)
        except Exception:
            # 统计钩子不能影响真实渲染。
            pass
    return _ORIGINAL_IMAGE_SAVE(self, fp, *args, **kwargs)


Image.Image.save = _patched_image_save


def _log_default(message: str) -> None:
    print(message, flush=True)


def _progress_default(percent: int, message: str) -> None:
    print(f"[{percent:3d}%] {message}", flush=True)


def _load_engine(filename: str):
    path = ENGINE_DIR / filename
    if not path.exists():
        raise FileNotFoundError(f"渲染引擎不存在：{path}")
    module_name = f"wallpaper_engine_{path.stem}_{abs(hash(str(path)))}"
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"无法加载渲染引擎：{path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def _hevc_encode_command(
    frame_dir: Path,
    fps: int,
    output: Path,
    log_file: Path,
    *,
    nvenc: bool,
) -> list[str]:
    frame_pattern = str(frame_dir / "frame_%04d.png")
    if nvenc:
        encoder = [
            "-an",
            "-c:v", "hevc_nvenc",
            "-preset", "p7",
            "-tune", "hq",
            "-rc", "vbr",
            "-cq", "19",
            "-b:v", "6M",
            "-maxrate", "12M",
            "-bufsize", "24M",
            "-rc-lookahead", "32",
            "-spatial-aq", "1",
            "-temporal-aq", "1",
            "-b_ref_mode", "middle",
            "-multipass", "fullres",
        ]
    else:
        encoder = [
            "-an",
            "-c:v", "libx265",
            "-preset", "medium",
            "-x265-params", "log-level=error:nal-hrd=cbr:force-cfr=1",
            "-b:v", "1000k",
            "-minrate", "1000k",
            "-maxrate", "1000k",
            "-bufsize", "2000k",
        ]
    return [
        ffmpeg_path(), "-y",
        "-framerate", str(fps),
        "-i", frame_pattern,
        *encoder,
        "-pix_fmt", "yuv420p",
        "-tag:v", "hvc1",
        "-movflags", "+faststart",
        str(output),
    ]


def _encode_frames(
    frame_dir: Path,
    output: Path,
    fps: int,
    log_file: Path,
    log: LogFn,
) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    nvenc, libx265 = resolve_encoder_availability({})
    if not nvenc and not libx265:
        raise RuntimeError("未检测到可用的 hevc_nvenc 或 libx265 编码器。")
    command = _hevc_encode_command(frame_dir, fps, output, log_file, nvenc=nvenc)
    encoder_name = "hevc_nvenc" if nvenc else "libx265"
    log(f"开始 HEVC 编码（{encoder_name}）……")
    with log_file.open("w", encoding="utf-8", errors="replace") as fh:
        fh.write("COMMAND:\n" + " ".join(command) + "\n\n")
        fh.flush()
        result = subprocess.run(
            command,
            stdout=fh,
            stderr=subprocess.STDOUT,
            creationflags=NO_WINDOW,
        )
    if result.returncode != 0:
        tail = ""
        try:
            lines = log_file.read_text(encoding="utf-8", errors="replace").splitlines()
            tail = "\n".join(lines[-40:])
        except Exception:
            pass
        raise RuntimeError(f"FFmpeg HEVC 编码失败，详见日志：{log_file}\n{tail}")
    if not output.exists() or output.stat().st_size < 10240:
        raise RuntimeError(f"编码输出不存在或过小：{output}")


def _probe_video(path: Path, expected_frames: int) -> dict:
    cmd = [
        ffprobe_path(), "-v", "error",
        "-show_entries",
        "stream=index,codec_type,codec_name,codec_tag_string,width,height,nb_frames,avg_frame_rate",
        "-show_entries", "format=duration,bit_rate,size,format_name",
        "-of", "json", str(path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    meta = json.loads(result.stdout)
    video_streams = [s for s in meta.get("streams", []) if s.get("codec_type") == "video"]
    audio_streams = [s for s in meta.get("streams", []) if s.get("codec_type") == "audio"]
    if len(video_streams) != 1:
        raise RuntimeError(f"视频流数量异常：{len(video_streams)}")
    video = video_streams[0]
    if video.get("codec_name") != "hevc":
        raise RuntimeError(f"编码不是 HEVC：{video.get('codec_name')}")
    if video.get("codec_tag_string") != "hvc1":
        raise RuntimeError(f"编码标签不是 hvc1：{video.get('codec_tag_string')}")
    if audio_streams:
        raise RuntimeError(f"纯画面预览不应包含音轨，实际 {len(audio_streams)} 条")
    actual_frames = int(video.get("nb_frames", "0") or 0)
    if expected_frames and actual_frames != expected_frames:
        raise RuntimeError(f"帧数不匹配：{actual_frames} != {expected_frames}")
    duration = float(meta.get("format", {}).get("duration", "0") or 0)
    if duration <= 0.5:
        raise RuntimeError(f"视频时长异常：{duration}")
    return {
        "width": video.get("width"),
        "height": video.get("height"),
        "frames": actual_frames,
        "fps": video.get("avg_frame_rate"),
        "duration": duration,
        "bit_rate": int(meta.get("format", {}).get("bit_rate", "0") or 0),
        "size": int(meta.get("format", {}).get("size", path.stat().st_size) or path.stat().st_size),
        "audio_streams": len(audio_streams),
    }


def _prepare_image(module, image_path: Path):
    image = Image.open(image_path).convert("RGB")
    size = module.safe_size(image.size[0], image.size[1])
    resized = image.resize(size, Image.Resampling.LANCZOS)
    return resized, np.asarray(resized).astype(np.float32), size


def _render_particle(module, image_path: Path, work_dir: Path, log: LogFn, progress: ProgressFn) -> Path:
    global _ACTIVE_FRAME_DIR, _FRAME_COUNT, _FRAME_HOOK

    fps = int(module.FPS)
    total = int(module.FRAMES_COUNT)
    frame_dir = work_dir / "particle"
    if frame_dir.exists():
        shutil.rmtree(frame_dir)
    frame_dir.mkdir(parents=True)

    base_img, base_arr, size = _prepare_image(module, image_path)
    rng = np.random.default_rng(21)
    cols, rows = 18, 18
    colors, targets_x, targets_y = [], [], []
    for yy in range(rows):
        for xx in range(cols):
            tx = int((xx + 0.5) * size[0] / cols)
            ty = int((yy + 0.5) * size[1] / rows)
            patch = base_arr[max(0, ty - 10):ty + 10, max(0, tx - 10):tx + 10]
            colors.append(tuple(patch.reshape(-1, 3).mean(axis=0).round().astype(int)))
            targets_x.append(tx)
            targets_y.append(ty)

    _FRAME_COUNT = 0
    _ACTIVE_FRAME_DIR = frame_dir
    _FRAME_HOOK = lambda n: progress(min(95, int(n / total * 95)), f"渲染帧 {n}/{total}")
    try:
        for n in range(total):
            frame = module.make_frame(
                base_arr, colors, (np.array(targets_x), np.array(targets_y)), n / fps, size
            )
            frame.save(frame_dir / f"frame_{n:04d}.png", compress_level=1)
    finally:
        _ACTIVE_FRAME_DIR = None
        _FRAME_HOOK = None

    output = work_dir / "particle-assemble-hevc.mp4"
    progress(97, "GPU 编码中")
    _encode_frames(frame_dir, output, fps, work_dir / "ffmpeg.log", log)
    shutil.rmtree(frame_dir, ignore_errors=True)
    return output


def _render_with_variant(
    module,
    preset: dict,
    image_path: Path,
    work_dir: Path,
    log: LogFn,
    progress: ProgressFn,
) -> Path:
    global _ACTIVE_FRAME_DIR, _FRAME_COUNT, _FRAME_HOOK

    variant = preset["variant"]
    fps = int(module.FPS)
    total = int(module.FRAMES_COUNT)
    frame_dir = work_dir / variant
    frame_dir.mkdir(parents=True, exist_ok=True)

    base_img, base_arr, size = _prepare_image(module, image_path)
    captured: dict[str, Path] = {}

    def fake_run(cmd):
        output = Path(cmd[-1])
        captured["output"] = output
        _encode_frames(frame_dir, output, fps, work_dir / "ffmpeg.log", log)

    module.FRAMES = work_dir
    module.OUT = work_dir
    module.run = fake_run

    _FRAME_COUNT = 0
    _ACTIVE_FRAME_DIR = frame_dir
    _FRAME_HOOK = lambda n: progress(min(95, int(n / total * 95)), f"渲染帧 {n}/{total}")
    progress(1, f"开始生成：{preset['name']}")
    try:
        if preset["kind"] == "cycle":
            blur_img = base_img.filter(ImageFilter.GaussianBlur(radius=12))
            blocks = module.build_blocks(*size)
            module.render_variant(variant, preset["description"], base_img, blur_img, blocks, size)
        else:
            module.render_variant(variant, preset["description"], base_arr, size)
    finally:
        _ACTIVE_FRAME_DIR = None
        _FRAME_HOOK = None

    output = captured.get("output")
    if output is None or not output.exists():
        candidates = list(work_dir.glob("*.mp4"))
        if not candidates:
            raise RuntimeError("渲染结束但未找到 MP4 输出。")
        output = max(candidates, key=lambda p: p.stat().st_mtime)

    progress(97, "GPU 编码完成，正在校验")
    return output


def render_preset(
    image_path: str | Path,
    preset_id: str,
    output_dir: str | Path | None = None,
    log: LogFn | None = None,
    progress: ProgressFn | None = None,
) -> dict:
    log_fn = log or _log_default
    progress_fn = progress or _progress_default

    image_path = Path(image_path).expanduser().resolve()
    if not image_path.exists() or not image_path.is_file():
        raise FileNotFoundError(f"图片不存在：{image_path}")

    preset = get_preset(preset_id)
    output_dir = Path(output_dir).expanduser().resolve() if output_dir else image_path.parent / "wallpaper-studio-output"
    output_dir.mkdir(parents=True, exist_ok=True)

    timestamp = time.strftime("%Y%m%d-%H%M%S")
    job_dir = output_dir / ".render-tmp" / f"{preset['id']}-{timestamp}"
    job_dir.mkdir(parents=True, exist_ok=True)

    log_fn(f"效果：{preset['name']}")
    log_fn(f"图片：{image_path}")
    log_fn(f"临时目录：{job_dir}")

    module = _load_engine(preset["engine"])
    expected_frames = int(getattr(module, "FRAMES_COUNT", int(round(preset["duration"] * 30))))

    try:
        if preset["kind"] == "particle":
            generated = _render_particle(module, image_path, job_dir, log_fn, progress_fn)
        else:
            generated = _render_with_variant(module, preset, image_path, job_dir, log_fn, progress_fn)

        meta = _probe_video(generated, expected_frames)

        final_name = f"{image_path.stem}__{preset['id']}__hevc.mp4"
        final_path = output_dir / final_name
        index = 1
        while final_path.exists():
            final_path = output_dir / f"{image_path.stem}__{preset['id']}__hevc-{index:02d}.mp4"
            index += 1
        shutil.move(str(generated), str(final_path))

        # 编码日志随成片保留，方便排查；临时帧目录由引擎自行清理。
        log_dest = final_path.with_suffix(".ffmpeg.log")
        src_log = job_dir / "ffmpeg.log"
        if src_log.exists():
            shutil.copy2(src_log, log_dest)

        shutil.rmtree(job_dir, ignore_errors=True)
        progress_fn(100, "完成")
        log_fn(f"输出：{final_path}")
        return {
            "output": str(final_path),
            "log": str(log_dest) if log_dest.exists() else None,
            "meta": meta,
            "preset": preset,
        }
    except Exception:
        log_fn(f"失败现场保留在：{job_dir}")
        raise
