import json
import subprocess
from pathlib import Path
import numpy as np

OUT = Path(r"J:\壁纸大全\wallpaper effects\animated-mist-five-fusion")
NO_WINDOW = 0x08000000 | 0x00000200
W, H, N = 160, 90, 240
report = []

for mp4 in sorted(OUT.glob("*.mp4")):
    cmd = [
        "ffmpeg", "-v", "error", "-i", str(mp4),
        "-vf", f"scale={W}:{H},format=gray", "-f", "rawvideo", "-"
    ]
    raw = subprocess.check_output(cmd, creationflags=NO_WINDOW)
    frames = np.frombuffer(raw, dtype=np.uint8).reshape(-1, H, W).astype(np.float32)
    if len(frames) != N:
        raise RuntimeError(f"{mp4.name}: decoded {len(frames)} frames")
    deltas = np.array([np.mean(np.abs(frames[i] - frames[i-1])) for i in range(1, N)])
    boundary = float(np.mean(np.abs(frames[0] - frames[-1])))
    median = float(np.median(deltas))
    max_delta = float(np.max(deltas))
    max_idx = int(np.argmax(deltas) + 1)
    spike_ratio = max_delta / max(median, 1e-6)
    item = {
        "file": mp4.name,
        "boundary_mean_abs": round(boundary, 4),
        "adjacent_mean_abs": round(float(np.mean(deltas)), 4),
        "median_delta": round(median, 4),
        "max_delta": round(max_delta, 4),
        "max_frame": max_idx,
        "max_to_median_ratio": round(spike_ratio, 2),
    }
    report.append(item)
    print(json.dumps(item, ensure_ascii=False))

Path(__file__).with_name("motion-continuity.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
)
