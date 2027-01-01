# -*- coding: utf-8 -*-
"""Wallpaper Motion 命令行入口。

CLI 与 GUI 共用 catalog 效果定义和 legacy_worker 渲染门禁，避免再维护一套
独立的编码、音轨和图片准备逻辑。
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import time
import uuid
from pathlib import Path

from . import legacy_worker
from .app_paths import jobs_dir
from .catalog import EFFECTS, RESOLUTIONS, VERSION
from .image_fit import FIT_CONTAIN_BLUR, FIT_COVER, normalize_fit_mode
from .media_tools import app_root

# 早期 CLI 预设只保留能与当前 catalog 正式效果一一对应的映射。
# 已下线效果和没有完全对应关系的旧预设不做近似映射，避免渲染成另一个效果。
LEGACY_PRESET_EFFECT_IDS = {
    "particle-arc-assemble": "arc-pixel-assemble",
    "full-restore-a": "assemble-full-restore",
    "glow-orbit-b": "orbit-glow-assemble",
    "slow-out-fast-back-b": "slow-drift-fast-back-b",
}

_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')


def _safe_stem(path: Path, limit: int = 60) -> str:
    stem = _INVALID_FILENAME_CHARS.sub("_", path.stem).strip(" ._")
    return (stem or "wallpaper")[:limit]


def resolve_effect(effect_id: str | None = None, preset: str | None = None) -> dict:
    if preset:
        effect_id = LEGACY_PRESET_EFFECT_IDS.get(preset)
        if not effect_id:
            raise ValueError(
                f"旧预设 {preset!r} 没有完全对应的正式效果，请改用 --effect 指定 catalog 效果 ID。"
            )
    effect = next((item for item in EFFECTS if item["id"] == effect_id), None)
    if effect is None:
        raise ValueError(f"未知效果 ID：{effect_id}")
    return effect


def build_cli_job(
    image: str | Path,
    effect: dict,
    resolution_key: str,
    fit_mode: str = FIT_COVER,
) -> tuple[dict, Path]:
    image_path = Path(image).expanduser().resolve()
    if not image_path.is_file():
        raise FileNotFoundError(f"图片不存在：{image_path}")
    if resolution_key not in RESOLUTIONS:
        raise ValueError(f"不支持的分辨率：{resolution_key}")
    normalized_fit_mode = normalize_fit_mode(fit_mode)

    timestamp = time.strftime("%Y%m%d-%H%M%S")
    job_id = f"cli-{timestamp}-{uuid.uuid4().hex[:8]}"
    work_dir = jobs_dir() / job_id / "work"
    work_dir.mkdir(parents=True, exist_ok=True)

    job = {
        "id": job_id,
        "version": VERSION,
        "mode": "cli",
        "image": str(image_path),
        "effect": effect,
        "resolution": RESOLUTIONS[resolution_key],
        "fit_mode": normalized_fit_mode,
        "work_dir": str(work_dir),
        "scripts_dir": str(app_root() / "legacy_scripts"),
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    (work_dir / "job.json").write_text(
        json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return job, work_dir


def _print_progress(percent: int, stage: str, **_extra) -> None:
    print(f"[{int(percent):3d}%] {stage}", flush=True)


def _unique_output_path(output_dir: Path, filename: str) -> Path:
    target = output_dir / filename
    if not target.exists():
        return target
    stamp = time.strftime("%H%M%S")
    stem = Path(filename).stem
    suffix = Path(filename).suffix
    candidate = output_dir / f"{stem}_{stamp}{suffix}"
    index = 1
    while candidate.exists():
        candidate = output_dir / f"{stem}_{stamp}-{index}{suffix}"
        index += 1
    return candidate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Pic-Motion 图片动效化与视频壁纸生成工具（命令行渲染）"
    )
    parser.add_argument("--image", required=True, help="输入图片路径")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--effect", choices=[item["id"] for item in EFFECTS], help="正式效果 ID")
    source.add_argument("--preset", help=argparse.SUPPRESS)
    parser.add_argument("--resolution", choices=list(RESOLUTIONS), default="1080p")
    parser.add_argument(
        "--fit-mode",
        choices=[FIT_COVER, FIT_CONTAIN_BLUR],
        default=FIT_COVER,
        help="横屏画布适配：cover=居中裁切填满；contain_blur=完整保留并模糊填充",
    )
    parser.add_argument("--output-dir", help="输出目录，默认图片旁的 wallpaper-studio-output")
    args = parser.parse_args(argv)

    try:
        effect = resolve_effect(args.effect, args.preset)
        job, work_dir = build_cli_job(args.image, effect, args.resolution, args.fit_mode)

        # CLI 直接在当前进程复用 GUI worker；PROGRESS 协议转换为普通终端进度。
        original_emit_progress = legacy_worker.emit_progress
        legacy_worker.emit_progress = _print_progress
        try:
            report = legacy_worker.run_job(job)
        finally:
            legacy_worker.emit_progress = original_emit_progress

        final_video = work_dir / "final.mp4"
        if not final_video.is_file():
            raise FileNotFoundError(f"渲染结束但未找到成片：{final_video}")

        image_path = Path(job["image"])
        output_dir = Path(
            args.output_dir or (image_path.parent / "wallpaper-studio-output")
        ).expanduser().resolve()
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = _unique_output_path(
            output_dir, f"{_safe_stem(image_path)}_{effect['id']}.mp4"
        )
        shutil.copy2(final_video, output_path)

        report["output_path"] = str(output_path)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        print(f"渲染失败：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
