# -*- coding: utf-8 -*-
"""把 26 个原始预览转成 Qt 友好的 H.264 代理和 JPG 海报。"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from wallpaper_studio.catalog import EFFECTS  # noqa: E402
from wallpaper_studio.media_tools import ffmpeg_path, ffprobe_path  # noqa: E402

NO_WINDOW = 0x08000000 | 0x00000200


def run(cmd: list[str]) -> None:
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding="utf-8", errors="replace",
                            creationflags=NO_WINDOW)
    if result.returncode != 0:
        raise RuntimeError("命令失败：\n" + " ".join(cmd) + "\n" + result.stderr[-4000:])


def probe(path: Path) -> dict:
    result = subprocess.run([
        ffprobe_path(), "-v", "error", "-show_streams", "-show_format",
        "-of", "json", str(path)
    ], capture_output=True, text=True, encoding="utf-8", errors="replace",
       creationflags=NO_WINDOW, check=True)
    return json.loads(result.stdout)


def main() -> int:
    source_root = ROOT / "assets" / "preview-source"
    proxy_dir = ROOT / "assets" / "preview-proxy"
    poster_dir = ROOT / "assets" / "posters"
    proxy_dir.mkdir(parents=True, exist_ok=True)
    poster_dir.mkdir(parents=True, exist_ok=True)

    for index, effect in enumerate(EFFECTS, 1):
        source = source_root / effect["preview_source"]
        proxy = proxy_dir / f"{effect['id']}.mp4"
        poster = poster_dir / f"{effect['id']}.jpg"
        if not source.exists():
            raise FileNotFoundError(source)

        print(f"[{index:02d}/{len(EFFECTS)}] {effect['name']}", flush=True)
        if not proxy.exists():
            run([
                ffmpeg_path(), "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(source),
                "-an", "-vf",
                "scale=960:540:force_original_aspect_ratio=decrease:flags=lanczos,"
                "pad=960:540:(ow-iw)/2:(oh-ih)/2:color=black,format=yuv420p",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "27",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                str(proxy),
            ])
        if not poster.exists():
            run([
                ffmpeg_path(), "-y", "-hide_banner", "-loglevel", "error",
                "-ss", "0.6", "-i", str(source), "-frames:v", "1",
                "-vf",
                "scale=960:540:force_original_aspect_ratio=decrease:flags=lanczos,"
                "pad=960:540:(ow-iw)/2:(oh-ih)/2:color=black,format=yuv420p",
                "-q:v", "3",
                str(poster),
            ])
        meta = probe(proxy)
        video = next(s for s in meta["streams"] if s["codec_type"] == "video")
        if video.get("codec_name") != "h264":
            raise RuntimeError(f"{proxy.name} 不是 H.264：{video.get('codec_name')}")
        print(f"  OK {video.get('width')}x{video.get('height')} {proxy.stat().st_size // 1024} KB", flush=True)

    print(f"DONE {len(EFFECTS)} previews")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
