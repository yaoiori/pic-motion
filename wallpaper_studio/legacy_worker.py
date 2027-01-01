# -*- coding: utf-8 -*-
"""隔离执行 26 款历史效果脚本，并统一输出规格、编码和门禁。

设计原则：
1. 不修改用户 D/J 盘原始脚本；每个任务复制到独立工作目录后改写路径。
2. 历史脚本只负责动画帧；FFmpeg 编码参数由本模块统一接管，保证无音轨、
   HEVC/hvc1、目标分辨率和 CBR 保底码率。
3. 脚本自带的旧门禁只用于兼容历史流程；最终以本模块的真实 ffprobe/解码门禁为准。
"""
from __future__ import annotations

import importlib.util
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path
from typing import Any

from PIL import Image, ImageFilter, ImageOps

from .catalog import VERSION
from .image_fit import FIT_CONTAIN_BLUR, FIT_COVER, normalize_fit_mode
from .media_tools import app_root, binary_signature, ffmpeg_path, ffprobe_path
from .motion_qc import analyze_video_safe, qc_sample_size
from .windowless import install_windowless_subprocess

install_windowless_subprocess()

NO_WINDOW = 0x08000000 | 0x00000200
PREPARED_NAME = "微信图片_20241011190735_clear.png"

_PATH_CONSTANTS = {
    "SRC": "input_dir",
    "SRC_IMAGE": "prepared",
    "BASE": "prepared",
    "SOURCE": "prepared",
    "OUT": "raw_out",
    "ROOT": "raw_out",
    "VIDEO_ROOT": "raw_out",
    "QA_ROOT": "qa_dir",
    "LOG_ROOT": "logs_dir",
    "BUILD": "build_dir",
    "WORK": "build_dir",
    "FRAMES": "frames_dir",
    "FRAMES_DIR": "frames_dir",
    "QA": "qa_dir",
    "LOG_DIR": "logs_dir",
    "RESULT": "result_json",
}

_VALUE_OPTS = {
    "-c:v", "-c:a", "-preset", "-tune", "-rc", "-b:v", "-minrate", "-maxrate",
    "-bufsize", "-crf", "-cq", "-qmin", "-qmax", "-cbr_padding", "-rc-lookahead",
    "-spatial-aq", "-temporal-aq", "-b_ref_mode", "-multipass", "-pix_fmt",
    "-tag:v", "-movflags", "-color_range", "-colorspace", "-color_primaries",
    "-color_trc", "-profile:v", "-level", "-g", "-bf", "-x265-params", "-vf",
    "-filter_complex", "-map",
}
_FLAG_OPTS = {"-shortest", "-an", "-y"}

_PROGRESS_STATE = {"total": 0, "done": 0, "last_emit": 0.0, "frames_dir": None}
_ORIGINAL_IMAGE_SAVE = Image.Image.save
_STDOUT_USABLE = True


def _emit_line(line: str) -> None:
    global _STDOUT_USABLE
    if not _STDOUT_USABLE:
        return
    try:
        print(line, flush=True)
    except (OSError, ValueError, AttributeError):
        # windowed 打包版从资源管理器/无控制台环境启动时，标准输出句柄可能无效。
        # GUI 正式任务通过 PIPE 启动，不受影响；自检模式会另行重定向到日志文件。
        _STDOUT_USABLE = False


def emit_progress(percent: int, stage: str, **extra: Any) -> None:
    payload = {"type": "progress", "percent": max(0, min(100, int(percent))), "stage": stage}
    payload.update(extra)
    # 协议行使用 ASCII 转义，避免 Windows 控制台/管道编码差异导致阶段中文乱码。
    _emit_line("PROGRESS " + json.dumps(payload, ensure_ascii=True))


def emit_result(payload: dict) -> None:
    _emit_line("RESULT " + json.dumps(payload, ensure_ascii=True))


def emit_error(message: str) -> None:
    _emit_line("ERROR " + json.dumps({"error": message}, ensure_ascii=True))


def _cover_canvas(image: Image.Image, width: int, height: int) -> Image.Image:
    """居中缩放并裁剪到目标比例，不生成左右模糊填充。"""
    sw, sh = image.size
    scale = max(width / sw, height / sh)
    rw = max(width, int(round(sw * scale)))
    rh = max(height, int(round(sh * scale)))
    resized = image.resize((rw, rh), Image.Resampling.LANCZOS)
    left = max(0, (rw - width) // 2)
    top = max(0, (rh - height) // 2)
    return resized.crop((left, top, left + width, top + height))


def _contain_blur_canvas(image: Image.Image, width: int, height: int) -> Image.Image:
    """完整保留人物：模糊背景填充 + 前景完整 contain，不裁掉身体和脸部。"""
    sw, sh = image.size
    scale = max(width / sw, height / sh)
    bw, bh = max(width, int(round(sw * scale))), max(height, int(round(sh * scale)))
    background = image.resize((bw, bh), Image.Resampling.LANCZOS)
    left = max(0, (bw - width) // 2)
    top = max(0, (bh - height) // 2)
    background = background.crop((left, top, left + width, top + height))
    background = background.filter(ImageFilter.GaussianBlur(radius=28))
    background = Image.blend(background, Image.new("RGB", (width, height), (8, 12, 22)), 0.28)

    fit = min(width / sw, height / sh)
    fw, fh = max(1, int(round(sw * fit))), max(1, int(round(sh * fit)))
    foreground = image.resize((fw, fh), Image.Resampling.LANCZOS)
    x, y = (width - fw) // 2, (height - fh) // 2
    canvas = background.copy()
    canvas.paste(foreground, (x, y))
    return canvas


def prepare_canvas(
    image_path: Path,
    width: int,
    height: int,
    target: Path,
    fit_mode: str = FIT_COVER,
) -> None:
    """按用户选择准备横屏画布；默认 cover，避免静默加入模糊侧边内容。"""
    image = ImageOps.exif_transpose(Image.open(image_path)).convert("RGB")
    mode = normalize_fit_mode(fit_mode)
    if mode == FIT_CONTAIN_BLUR:
        canvas = _contain_blur_canvas(image, width, height)
    else:
        canvas = _cover_canvas(image, width, height)

    target.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(target, quality=96, subsampling=0)


def rewrite_script_paths(script_path: Path, values: dict[str, Path], *, target_w: int, target_h: int,
                         render_size: str, native_size: list[int] | None,
                         force_dimensions: bool = False) -> None:
    text = script_path.read_text(encoding="utf-8")
    path_re = re.compile(
        r"^(?P<indent>\s*)(?P<name>" + "|".join(_PATH_CONSTANTS) + r")\s*=\s*.*$",
        re.MULTILINE,
    )

    def repl(match: re.Match) -> str:
        name = match.group("name")
        indent = match.group("indent")
        original_line = match.group(0)
        # 部分 60fps 脚本里 FRAMES 是帧数（int），另一些脚本里 FRAMES 是帧目录（Path）。
        # 不能只按变量名替换，否则会把 range(FRAMES) 改成 range(WindowsPath(...))。
        if name == "FRAMES" and re.search(r"=\s*(?:int\s*\(|round\s*\(|FPS\b|DURATION\b|\d)", original_line):
            return original_line
        if name == "BUILD" and script_path.name in {
            "render_rim_smooth_three.py",
            "render_v1_first_half.py",
            "render_v9_8s.py",
            "render_v10_16s.py",
        }:
            value = values["scripts_dir"]
        elif name == "SRC" and re.search(r"\.(?:png|jpe?g|webp|bmp|tiff?|avif)(?:['\"]|$)", original_line, re.I):
            # 少数脚本把 SRC 直接定义为图片文件，而不是素材目录。
            value = values["prepared"]
        else:
            value = values[_PATH_CONSTANTS[name]]
        return f"{indent}{name} = Path(r'{value}')"

    text = path_re.sub(repl, text)

    if render_size == "target" or not native_size or force_dimensions:
        text = re.sub(
            r"^(\s*)W,\s*H\s*=\s*\d+\s*,\s*\d+\s*$",
            lambda m: f"{m.group(1)}W, H = {target_w}, {target_h}",
            text,
            flags=re.MULTILINE,
        )
        text = re.sub(
            r"^(\s*)WIDTH,\s*HEIGHT\s*=\s*\d+\s*,\s*\d+\s*$",
            lambda m: f"{m.group(1)}WIDTH, HEIGHT = {target_w}, {target_h}",
            text,
            flags=re.MULTILINE,
        )
        if force_dimensions:
            # 低频柔光/雾层使用半分辨率缓冲；4:3 画布也要同步改变缓冲比例，
            # 否则半分辨率层会被非等比放大。
            low_w, low_h = max(2, target_w // 2), max(2, target_h // 2)
            text = re.sub(
                r"^(\s*)LW,\s*LH\s*=\s*\d+\s*,\s*\d+\s*(?:#.*)?$",
                lambda m: f"{m.group(1)}LW, LH = {low_w}, {low_h}",
                text,
                flags=re.MULTILINE,
            )

    script_path.write_text(text, encoding="utf-8")


def install_image_progress_hook(frames_dir: Path, total: int) -> None:
    _PROGRESS_STATE.update(total=max(1, total), done=0, last_emit=0.0, frames_dir=frames_dir.resolve())

    def patched_save(self, fp, *args, **kwargs):
        result = _ORIGINAL_IMAGE_SAVE(self, fp, *args, **kwargs)
        try:
            path = Path(fp).resolve()
            root = _PROGRESS_STATE["frames_dir"]
            if root is not None and path.suffix.lower() == ".png" and path.is_relative_to(root):
                _PROGRESS_STATE["done"] += 1
                now = time.time()
                if now - _PROGRESS_STATE["last_emit"] > 0.4 or _PROGRESS_STATE["done"] % 20 == 0:
                    _PROGRESS_STATE["last_emit"] = now
                    percent = min(94, int(8 + 86 * _PROGRESS_STATE["done"] / _PROGRESS_STATE["total"]))
                    emit_progress(percent, f"渲染动画帧 {_PROGRESS_STATE['done']}/{_PROGRESS_STATE['total']}")
        except Exception:
            pass
        return result

    Image.Image.save = patched_save


def probe_encoder(encoder: str, extra_args: list[str] | None = None) -> bool:
    """用极短黑场验证编码器和关键参数在当前机器/驱动上是否真的可用。"""
    ffmpeg = ffmpeg_path()
    cmd = [
        ffmpeg, "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", "color=black:s=256x144:r=30:d=0.1",
        "-an", "-c:v", encoder,
        *(extra_args or []),
        "-f", "null", "-",
    ]
    try:
        result = subprocess.run(
            cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            creationflags=NO_WINDOW, timeout=30,
        )
        return result.returncode == 0
    except Exception:
        return False


def probe_nvenc() -> bool:
    # 尽量覆盖正式编码使用的关键参数；旧驱动不支持某个参数时安全回退 CPU 编码。
    return probe_encoder(
        "hevc_nvenc",
        [
            "-preset", "p7", "-tune", "hq",
            "-rc", "cbr", "-b:v", "1000k", "-minrate", "1000k", "-maxrate", "1000k",
            "-bufsize", "2000k", "-cbr_padding", "1",
            "-rc-lookahead", "32", "-spatial-aq", "1", "-temporal-aq", "1",
            "-b_ref_mode", "middle", "-multipass", "fullres",
            "-pix_fmt", "yuv420p", "-tag:v", "hvc1",
        ],
    )


def probe_libx265() -> bool:
    return probe_encoder(
        "libx265",
        [
            "-preset", "ultrafast",
            "-x265-params", "log-level=error:nal-hrd=cbr:force-cfr=1",
            "-b:v", "1000k", "-pix_fmt", "yuv420p", "-tag:v", "hvc1",
        ],
    )


def resolve_encoder_availability(job: dict[str, Any]) -> tuple[bool, bool]:
    """优先复用 GUI 后台预热结果；校验失败时在 worker 内重新探测。"""
    hint = job.get("encoder_hint")
    if isinstance(hint, dict):
        try:
            ffmpeg_exe = ffmpeg_path()
            ffprobe_exe = ffprobe_path()
            age = time.time() - float(hint.get("created_at_epoch", 0))
            if (
                0.0 <= age <= 7200.0
                and hint.get("ffmpeg_path") == ffmpeg_exe
                and hint.get("ffprobe_path") == ffprobe_exe
                and hint.get("ffmpeg_signature") == binary_signature(ffmpeg_exe)
                and hint.get("ffprobe_signature") == binary_signature(ffprobe_exe)
                and isinstance(hint.get("nvenc"), bool)
                and isinstance(hint.get("libx265"), bool)
            ):
                return bool(hint["nvenc"]), bool(hint["libx265"])
        except Exception:
            pass

    nvenc = probe_nvenc()
    libx265 = probe_libx265() if not nvenc else False
    return nvenc, libx265


class CommandRewriter:
    def __init__(
        self,
        target_w: int,
        target_h: int,
        bitrate_kbps: int,
        nvenc: bool,
        source_w: int | None = None,
        source_h: int | None = None,
    ):
        self.target_w = target_w
        self.target_h = target_h
        self.source_w = source_w or target_w
        self.source_h = source_h or target_h
        self.bitrate = bitrate_kbps
        self.nvenc = nvenc
        self.ffmpeg = ffmpeg_path()
        self.ffprobe = ffprobe_path()
        source_aspect = self.source_w / max(1, self.source_h)
        target_aspect = self.target_w / max(1, self.target_h)
        self.blur_fill = abs(source_aspect - target_aspect) > 0.02

    def _video_filter_args(self) -> list[str]:
        """同比例缩放；仅在引擎实际画幅与成品不一致时用模糊背景兜底。"""
        if not self.blur_fill:
            scale = f"scale={self.target_w}:{self.target_h}:flags=lanczos"
            return ["-vf", scale]

        w, h = self.target_w, self.target_h
        filter_complex = (
            "[0:v:0]split=2[base][foreground];"
            f"[base]scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={w}:{h},setsar=1,gblur=sigma=22,"
            "eq=brightness=-0.10:saturation=1.04[background];"
            f"[foreground]scale={w}:{h}:force_original_aspect_ratio=decrease:flags=lanczos,"
            "setsar=1[foreground_fit];"
            "[background][foreground_fit]overlay=(W-w)/2:(H-h)/2:format=auto,"
            "format=yuv420p[outv]"
        )
        return ["-filter_complex", filter_complex]

    def rewrite(self, cmd: list[str] | tuple[str, ...]) -> list[str]:
        if not cmd or not isinstance(cmd[0], str):
            return list(cmd)
        exe = Path(cmd[0]).name.lower()
        if exe == "ffprobe":
            return [self.ffprobe] + [str(x) for x in cmd[1:]]
        if exe != "ffmpeg":
            return [str(x) for x in cmd]

        tokens = [str(x) for x in cmd]
        tokens[0] = self.ffmpeg

        # 去掉旧脚本强制添加的静音 AAC 输入。
        cleaned: list[str] = []
        i = 0
        while i < len(tokens):
            if tokens[i] == "-f" and i + 1 < len(tokens) and tokens[i + 1] == "lavfi":
                i += 2
                continue
            if tokens[i] == "-i" and i + 1 < len(tokens) and "anullsrc" in tokens[i + 1]:
                i += 2
                continue
            cleaned.append(tokens[i])
            i += 1
        tokens = cleaned

        if not tokens or not tokens[-1].lower().endswith(".mp4"):
            return tokens

        last_input_value = -1
        for idx, token in enumerate(tokens):
            if token == "-i" and idx + 1 < len(tokens):
                last_input_value = idx + 1
        if last_input_value < 0:
            return tokens

        prefix = tokens[: last_input_value + 1]
        output_path = tokens[-1]
        output_options = tokens[last_input_value + 1 : -1]

        filtered: list[str] = []
        skip_value = False
        for token in output_options:
            if skip_value:
                skip_value = False
                continue
            if token in _VALUE_OPTS:
                skip_value = True
                continue
            if token in _FLAG_OPTS:
                continue
            filtered.append(token)

        filter_args = self._video_filter_args()
        video_map = ["-map", "[outv]"] if self.blur_fill else ["-map", "0:v:0"]
        if self.nvenc:
            encoder = [
                "-an",
                "-c:v", "hevc_nvenc", "-preset", "p7", "-tune", "hq",
                "-rc", "cbr", "-b:v", f"{self.bitrate}k",
                "-minrate", f"{self.bitrate}k", "-maxrate", f"{self.bitrate}k",
                "-bufsize", f"{self.bitrate * 2}k", "-cbr_padding", "1",
                "-rc-lookahead", "32", "-spatial-aq", "1", "-temporal-aq", "1",
                "-b_ref_mode", "middle", "-multipass", "fullres",
                "-pix_fmt", "yuv420p", "-tag:v", "hvc1",
            ]
        else:
            encoder = [
                "-an",
                "-c:v", "libx265", "-preset", "medium",
                "-x265-params", "log-level=error:nal-hrd=cbr:force-cfr=1",
                "-b:v", f"{self.bitrate}k",
                "-minrate", f"{self.bitrate}k", "-maxrate", f"{self.bitrate}k",
                "-bufsize", f"{self.bitrate * 2}k",
                "-pix_fmt", "yuv420p", "-tag:v", "hvc1",
            ]

        return prefix + filtered + filter_args + video_map + encoder + [output_path]


def install_subprocess_patch(rewriter: CommandRewriter) -> None:
    real_popen = subprocess.Popen

    class PatchedPopen(real_popen):
        def __init__(self, args, *pargs, **kwargs):
            if isinstance(args, (list, tuple)):
                args = rewriter.rewrite(args)
            super().__init__(args, *pargs, **kwargs)

    subprocess.Popen = PatchedPopen


def _compat_probe(real_probe, module, *, expect_audio: bool, native: bool):
    def wrapped(path, *args, **kwargs):
        meta = real_probe(path, *args, **kwargs)
        streams = meta.get("streams", [])
        video = next((s for s in streams if s.get("codec_type") == "video"), None)
        audio = [s for s in streams if s.get("codec_type") == "audio"]
        if video is not None:
            if native and hasattr(module, "W") and hasattr(module, "H"):
                video["width"] = module.W
                video["height"] = module.H
            # 旧脚本内部码率上限只用于历史自检；真实规格由最终门禁校验。
            video["bit_rate"] = str(min(int(video.get("bit_rate") or 900_000), 900_000))
            if not audio and expect_audio:
                streams.append({"codec_type": "audio", "codec_name": "aac", "channels": 2})
        if "format" in meta:
            meta["format"]["bit_rate"] = str(min(int(meta["format"].get("bit_rate") or 900_000), 900_000))
        return meta

    return wrapped


def patch_legacy_probes(module, adapter: str, native: bool) -> None:
    expect_audio = adapter in {"ten_schedule", "rim_variant"}
    for name in ("probe", "ffprobe_json"):
        original = getattr(module, name, None)
        if callable(original):
            setattr(module, name, _compat_probe(original, module, expect_audio=expect_audio, native=native))


def _set_variant_list(module, variant: str | None) -> None:
    variants = getattr(module, "VARIANTS", None)
    if not variants or not variant:
        return
    if isinstance(variants[0], tuple):
        module.VARIANTS = [item for item in variants if item[0] == variant]
    elif isinstance(variants[0], dict):
        module.VARIANTS = [item for item in variants if item.get("key") == variant or item.get("tag") == variant]
    else:
        module.VARIANTS = [item for item in variants if getattr(item, "tag", None) == variant]


def run_adapter(module, effect: dict, job: dict, prepared: Path) -> None:
    engine = effect["engine"]
    adapter = engine["adapter"]
    variant = engine.get("variant")
    old_argv = sys.argv[:]
    try:
        if adapter == "main_variant":
            _set_variant_list(module, variant)
            if engine.get("render_duration"):
                module.DURATION = float(engine["render_duration"])
                module.FRAMES_COUNT = int(round(module.FPS * module.DURATION))
            if hasattr(module, "source_image"):
                module.source_image = lambda: prepared
            module.main()

        elif adapter == "particle_main":
            module.source_image = lambda: prepared
            module.main()

        elif adapter == "parallax_c":
            module.render_video(str(prepared), "prepared", "C", 1)

        elif adapter == "smooth_variant":
            _set_variant_list(module, variant)
            module.main()

        elif adapter == "rim_variant":
            _set_variant_list(module, variant)
            module.main()

        elif adapter == "mist_only":
            sys.argv = ["render_mist_five_fusion.py", "--only", variant]
            module.main()

        elif adapter in {"orbit_only", "coordinated_only"}:
            sys.argv = ["legacy_render.py", "--only", variant]
            module.main()

        elif adapter == "combined_grand":
            module.PRESETS = {variant: module.PRESETS[variant]}
            module.render()

        elif adapter == "head_render":
            module.render()

        elif adapter == "ab_chain":
            module.source_image = lambda: prepared
            module.main()

        elif adapter == "ten_schedule":
            timeline_duration = engine.get("timeline_duration") or engine.get("render_duration") or 16.0
            render_duration = engine.get("render_duration") or timeline_duration
            module.DURATION = float(timeline_duration)
            if engine.get("segment") is not None:
                module.SEGMENT = float(engine["segment"])
            if engine.get("fade") is not None:
                module.FADE = float(engine["fade"])
            module.FRAMES_COUNT = int(round(module.FPS * float(render_duration)))
            base, size, _src = module.load_base()
            name = engine.get("output_match") or "custom-effect"
            module.render_variant(name, engine.get("schedule", []), int(engine.get("seed") or 1), base, size)

        else:
            raise RuntimeError(f"未知效果适配器：{adapter}")
    finally:
        sys.argv = old_argv


def find_output(raw_out: Path, match: str) -> Path:
    mp4s = [p for p in raw_out.rglob("*.mp4") if p.is_file()]
    if not mp4s:
        raise FileNotFoundError(f"渲染结束但未找到 MP4：{raw_out}")
    key = match.lower()
    matched = [p for p in mp4s if key in p.name.lower()]
    candidates = matched or mp4s
    return max(candidates, key=lambda p: p.stat().st_mtime)


def real_probe(path: Path) -> dict:
    cmd = [
        ffprobe_path(), "-v", "error", "-show_entries",
        "stream=index,codec_type,codec_name,codec_tag_string,width,height,nb_frames,avg_frame_rate,bit_rate,duration",
        "-show_entries", "format=duration,bit_rate,size,format_name",
        "-of", "json", str(path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True, creationflags=NO_WINDOW)
    return json.loads(result.stdout)


def final_gate(path: Path, effect: dict, resolution: dict) -> dict:
    meta = real_probe(path)
    streams = meta.get("streams", [])
    videos = [s for s in streams if s.get("codec_type") == "video"]
    audios = [s for s in streams if s.get("codec_type") == "audio"]
    if len(videos) != 1:
        raise RuntimeError(f"视频流数量异常：{len(videos)}")
    if audios:
        raise RuntimeError(f"纯画面壁纸不应包含音轨，实际 {len(audios)} 条")
    video = videos[0]
    if video.get("codec_name") != "hevc":
        raise RuntimeError(f"编码不是 HEVC：{video.get('codec_name')}")
    if video.get("codec_tag_string") != "hvc1":
        raise RuntimeError(f"编码标签不是 hvc1：{video.get('codec_tag_string')}")
    if int(video.get("width", 0)) != resolution["width"] or int(video.get("height", 0)) != resolution["height"]:
        raise RuntimeError(
            f"分辨率不符：{video.get('width')}x{video.get('height')} != "
            f"{resolution['width']}x{resolution['height']}"
        )
    duration = float(meta.get("format", {}).get("duration") or video.get("duration") or 0)
    expected = float(effect.get("duration") or 0)
    if expected and abs(duration - expected) > 1.2:
        raise RuntimeError(f"时长异常：{duration:.2f}s，预期约 {expected:.2f}s")

    video_bitrate = int(video.get("bit_rate") or 0)
    format_bitrate = int(meta.get("format", {}).get("bit_rate") or 0)
    bitrate = max(video_bitrate, format_bitrate)
    floor_bps = int(resolution["floor_kbps"]) * 1000
    if bitrate < floor_bps:
        raise RuntimeError(f"码率低于保底：{bitrate} < {floor_bps} bps")

    decode = subprocess.run(
        [ffmpeg_path(), "-v", "error", "-i", str(path), "-f", "null", "-"],
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=NO_WINDOW,
    )
    if decode.returncode != 0:
        raise RuntimeError("FFmpeg 完整解码校验失败：\n" + decode.stderr.decode("utf-8", "ignore")[-3000:])

    return {
        "width": video.get("width"),
        "height": video.get("height"),
        "fps": video.get("avg_frame_rate"),
        "frames": int(video.get("nb_frames") or 0),
        "duration": duration,
        "video_bitrate_bps": video_bitrate,
        "format_bitrate_bps": format_bitrate,
        "bitrate_bps": bitrate,
        "size_bytes": int(meta.get("format", {}).get("size") or path.stat().st_size),
        "audio_streams": 0,
        "codec": video.get("codec_name"),
        "tag": video.get("codec_tag_string"),
    }


def make_cover(video: Path, cover: Path) -> None:
    at = "0.5"
    cmd = [
        ffmpeg_path(), "-y", "-v", "error", "-ss", at, "-i", str(video),
        "-frames:v", "1", "-q:v", "3", str(cover),
    ]
    subprocess.run(cmd, check=True, creationflags=NO_WINDOW)


def resolve_engine_size(
    resolution: dict,
    render_size: str,
    native_size: list[int] | None,
) -> tuple[int, int, bool]:
    """决定历史脚本画布尺寸。

    4:3 成品直接使用 4:3 引擎画布，并由脚本改写阶段同步 W/H、WIDTH/HEIGHT
    和低频缓冲尺寸；不再先渲染 16:9 再用模糊边补白。
    """
    output_w, output_h = int(resolution["width"]), int(resolution["height"])
    output_aspect = output_w / max(1, output_h)
    is_4x3_output = math.isclose(output_aspect, 4.0 / 3.0, rel_tol=1e-6)

    if is_4x3_output:
        return output_w, output_h, True

    if render_size == "native720" and native_size:
        return int(native_size[0]), int(native_size[1]), False

    return output_w, output_h, False


def run_job(job: dict) -> dict:
    effect = job["effect"]
    resolution = job["resolution"]
    work = Path(job["work_dir"]).resolve()
    input_dir = work / "input"
    scripts_dir = work / "scripts"
    raw_out = work / "raw_out"
    build_dir = work / "build"
    frames_dir = work / "frames"
    qa_dir = work / "qa"
    logs_dir = work / "logs"
    for directory in (input_dir, scripts_dir, raw_out, build_dir, frames_dir, qa_dir, logs_dir):
        directory.mkdir(parents=True, exist_ok=True)

    timing_started = time.monotonic()
    timing_last = timing_started
    timings: dict[str, float] = {}

    def timing_mark(stage_name: str) -> None:
        nonlocal timing_last
        now = time.monotonic()
        elapsed = now - timing_last
        timings[stage_name] = round(elapsed, 3)
        print(
            f"TIMING {stage_name} +{elapsed:.2f}s "
            f"total {now - timing_started:.2f}s",
            flush=True,
        )
        timing_last = now

    engine = effect["engine"]
    native_size = engine.get("native_size")
    render_size = engine.get("render_size", "target")
    fit_mode = normalize_fit_mode(job.get("fit_mode"))
    output_w, output_h = int(resolution["width"]), int(resolution["height"])
    engine_w, engine_h, is_4x3_output = resolve_engine_size(
        resolution, render_size, native_size
    )

    prepared = input_dir / PREPARED_NAME
    emit_progress(2, "准备图片与画布")
    prepare_canvas(Path(job["image"]), engine_w, engine_h, prepared, fit_mode=fit_mode)
    timing_mark("prepare_canvas")

    source_scripts = Path(job.get("scripts_dir") or (app_root() / "legacy_scripts"))
    if not source_scripts.exists():
        source_scripts = app_root() / "legacy_scripts"
    for py in source_scripts.glob("*.py"):
        shutil.copy2(py, scripts_dir / py.name)

    values = {
        "input_dir": input_dir,
        "prepared": prepared,
        "raw_out": raw_out,
        "build_dir": build_dir,
        "frames_dir": frames_dir,
        "qa_dir": qa_dir,
        "logs_dir": logs_dir,
        "result_json": build_dir / "result.json",
        "scripts_dir": scripts_dir,
    }
    for py in scripts_dir.glob("*.py"):
        rewrite_script_paths(
            py, values,
            target_w=engine_w, target_h=engine_h,
            render_size=render_size, native_size=native_size,
            force_dimensions=is_4x3_output,
        )
    timing_mark("copy_and_rewrite_scripts")

    total_frames = int(round(float(effect.get("duration") or 8) * int(effect.get("fps") or 30)))
    install_image_progress_hook(frames_dir, total_frames)

    nvenc, libx265 = resolve_encoder_availability(job)
    if not nvenc and not libx265:
        raise RuntimeError(
            "未检测到可用的 hevc_nvenc 或 libx265 编码器。"
            "请确认软件 bin 目录中的 FFmpeg 完整，或安装匹配的 NVIDIA 显卡驱动后重试。"
        )
    emit_progress(5, "检测 GPU 编码环境", nvenc=nvenc)
    rewriter = CommandRewriter(
        output_w, output_h,
        int(resolution["bitrate_kbps"]), nvenc,
        source_w=engine_w, source_h=engine_h,
    )
    install_subprocess_patch(rewriter)

    script_name = engine["script"]
    script_path = scripts_dir / script_name
    if not script_path.exists():
        raise FileNotFoundError(f"缺少效果脚本：{script_name}")

    emit_progress(8, f"加载效果引擎：{effect['name']}")
    sys.path.insert(0, str(scripts_dir))
    module_name = "legacy_engine_" + re.sub(r"[^0-9a-zA-Z_]+", "_", effect["id"])
    spec = importlib.util.spec_from_file_location(module_name, script_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"无法加载效果脚本：{script_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    timing_mark("load_effect_engine")
    native = render_size == "native720" and bool(native_size)
    patch_legacy_probes(module, engine["adapter"], native)

    emit_progress(10, "开始渲染动画")
    legacy_warning = ""
    try:
        run_adapter(module, effect, job, prepared)
    except Exception as legacy_exc:
        # 历史脚本常在成片编码完成后继续生成接触表/旧门禁；
        # 只要成片已经落盘，就交给软件自己的真实 ffprobe 与解码门禁判定。
        try:
            raw_video = find_output(raw_out, engine.get("output_match", ""))
        except Exception:
            raise
        legacy_warning = f"历史脚本后处理已忽略：{type(legacy_exc).__name__}: {legacy_exc}"
        emit_progress(12, "成片已生成，正在执行软件门禁")
    timing_mark("render_adapter")

    emit_progress(96, "定位成片并执行真实门禁")
    raw_video = find_output(raw_out, engine.get("output_match", ""))
    final_video = work / "final.mp4"
    shutil.copy2(raw_video, final_video)
    timing_mark("locate_and_copy_output")

    meta = final_gate(final_video, effect, resolution)
    timing_mark("final_gate")

    emit_progress(97, "分析运动闭环与帧差")
    qc_width, qc_height = qc_sample_size(resolution)
    motion_qc = analyze_video_safe(final_video, qc_width, qc_height)
    timing_mark("motion_qc")

    cover = work / "cover.jpg"
    make_cover(final_video, cover)
    timing_mark("make_cover")

    report = {
        "effect_id": effect["id"],
        "effect_name": effect["name"],
        "category": effect["category"],
        "version": job.get("version", VERSION),
        "source_image": job["image"],
        "resolution": resolution,
        "fit_mode": fit_mode,
        "engine_size": {"width": engine_w, "height": engine_h},
        "output_fit": (
            "proportional_blur_fill"
            if rewriter.blur_fill
            else "native_canvas_fill"
            if is_4x3_output
            else "proportional_scale"
        ),
        "encoder": "hevc_nvenc" if nvenc else "libx265",
        "timings_seconds": timings,
        "total_seconds": round(time.monotonic() - timing_started, 3),
        "video": meta,
        "motion_qc": motion_qc,
        "cover": str(cover),
        "raw_output": str(raw_video),
        "legacy_warning": legacy_warning,
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    (work / "制作报告.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    emit_progress(100, "完成")
    return report


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--job" not in argv:
        print("ERROR missing --job", file=sys.stderr)
        return 2
    job_path = Path(argv[argv.index("--job") + 1])
    job = json.loads(job_path.read_text(encoding="utf-8"))
    try:
        report = run_job(job)
        emit_result(report)
        return 0
    except Exception as exc:
        traceback.print_exc()
        emit_error(str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
