from pathlib import Path
import argparse
import math
import random
import subprocess

import cv2
import numpy as np

BASE = Path(r"D:\静图变动图\制作设计\成片档案\04-波浪流体与轻故障\流体波纹色散版\render-work\base-frame-0.png")
SOURCE = Path(r"D:\静图变动图\videos\04-波浪流体与轻故障\流体波纹色散版\character__5-fluid-waves__10s-1000k.mp4")
ROOT = Path(r"D:\静图变动图\videos\03-人物微动与视差漂移\drift-head-1000k")
WORK = Path(r"D:\静图变动图\制作设计\成片档案\03-人物微动与视差漂移\drift-head-1000k\render-work")
W, H = 1918, 1080
N = 300


def imread_unicode(path: Path) -> np.ndarray:
    data = np.fromfile(str(path), dtype=np.uint8)
    return cv2.imdecode(data, cv2.IMREAD_COLOR)


def imwrite_unicode(path: Path, img: np.ndarray) -> None:
    ok, buf = cv2.imencode(path.suffix, img, [cv2.IMWRITE_JPEG_QUALITY, 90])
    if not ok:
        raise RuntimeError(f"encode image failed: {path}")
    buf.tofile(str(path))


base = imread_unicode(BASE)
if base.shape[1] != W or base.shape[0] != H:
    base = cv2.resize(base, (W, H), interpolation=cv2.INTER_LANCZOS4)

yy, xx = np.mgrid[0:H, 0:W]
xn = xx / W
yn = yy / H

central_mask = (
    ((xx - W / 2.0) / 430.0) ** 2 + ((yy - H / 2.0 + 20.0) / 540.0) ** 2 <= 1.0
).astype(np.uint8) * 255
central_mask = cv2.GaussianBlur(central_mask, (0, 0), 22.0)
central_f = central_mask.astype(np.float32) / 255.0
outside_f = 1.0 - central_f

face_mask = (
    ((xx - W / 2.0) / 170.0) ** 2 + ((yy - H * 0.28) / 210.0) ** 2 <= 1.0
).astype(np.uint8) * 255
face_mask = cv2.GaussianBlur(face_mask, (0, 0), 12.0)
face_f = face_mask.astype(np.float32) / 255.0

head_mask = (
    ((xx - W / 2.0) / 220.0) ** 2 + ((yy - H * 0.25) / 270.0) ** 2 <= 1.0
).astype(np.uint8) * 255
head_mask = cv2.GaussianBlur(head_mask, (0, 0), 18.0)
head_f = head_mask.astype(np.float32) / 255.0

mid_band = np.exp(-((yn - 0.55) / 0.28) ** 2)
mid_f = np.clip(central_f * (1.0 - face_f) * 0.85 + outside_f * 0.30 * mid_band, 0.0, 1.0)
head_wave_f = head_f * 0.75


def smoothstep(e0: float, e1: float, x: float) -> float:
    x = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return x * x * (3.0 - 2.0 * x)


def timing(i: int) -> tuple[float, float]:
    t = i / (N - 1)
    pulse = 0.92 + 0.08 * math.sin(2.0 * math.pi * t)
    return t, pulse


def fast_blur(img: np.ndarray, sigma: float) -> np.ndarray:
    if sigma <= 0.001:
        return img
    h, w = img.shape[:2]
    small = cv2.resize(img, (max(1, w // 4), max(1, h // 4)), interpolation=cv2.INTER_AREA)
    small = cv2.GaussianBlur(small, (0, 0), sigma / 4.0)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)


def character_motion(img: np.ndarray, p: dict, t: float, amp: float) -> np.ndarray:
    ripple = p["ripple"] * amp
    face_weight = 1.0 - 0.65 * face_f
    dx_local = ripple * np.sin(2.0 * math.pi * (3.0 * yn + 2.0 * t) + p["phase"]) * central_f * face_weight
    dy_local = ripple * 0.5 * np.sin(2.0 * math.pi * (4.0 * xn - 2.0 * t) + p["phase"]) * central_f * face_weight
    map_x = (xx + dx_local).astype(np.float32)
    map_y = (yy + dy_local).astype(np.float32)
    local = cv2.remap(img, map_x, map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)

    angle = p["rot"] * math.sin(2.0 * math.pi * t + p["phase"])
    tx = p["dx"] * amp * math.sin(2.0 * math.pi * t + p["phase"])
    ty = p["dy"] * amp * math.sin(4.0 * math.pi * t + p["phase"])
    zoom = 1.0 + p["zoom"] * amp * (0.5 + 0.5 * math.sin(4.0 * math.pi * t + p["phase"]))
    matrix = cv2.getRotationMatrix2D((W / 2.0, H / 2.0), angle, zoom)
    matrix[0, 2] += tx
    matrix[1, 2] += ty
    moved = cv2.warpAffine(local, matrix, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    return (moved * central_f[..., None] + img * (1.0 - central_f[..., None])).astype(np.uint8)


def background_wave(img: np.ndarray, p: dict, t: float, amp: float) -> np.ndarray:
    broad = np.sin(2.0 * math.pi * (3.0 * yn + 2.0 * t)) + 0.5 * np.sin(2.0 * math.pi * (5.0 * yn - 3.0 * t))
    diagonal = 0.55 * np.sin(2.0 * math.pi * (4.0 * xn + 3.0 * yn - 2.5 * t))
    vertical = 0.35 * np.sin(2.0 * math.pi * (3.0 * xn + 2.0 * t))
    middle = np.sin(2.0 * math.pi * (2.0 * yn + 1.5 * t)) + 0.45 * np.sin(2.0 * math.pi * (3.0 * xn - 2.0 * t))
    head_soft = np.sin(2.0 * math.pi * (1.6 * yn + 1.2 * t)) + 0.40 * np.sin(2.0 * math.pi * (2.0 * xn - 1.4 * t))
    dx = p["wave"] * amp * (broad + diagonal) * outside_f
    dy = p["wave"] * 0.6 * amp * (vertical + 0.5 * broad) * outside_f
    dx += p["midWave"] * amp * middle * mid_f
    dy += p["midWave"] * 0.55 * amp * middle * mid_f
    dx += p["headWave"] * amp * head_soft * head_wave_f
    dy += p["headWave"] * 0.55 * amp * head_soft * head_wave_f
    map_x = (xx + dx).astype(np.float32)
    map_y = (yy + dy).astype(np.float32)
    return cv2.remap(img, map_x, map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def shift_channel(channel: np.ndarray, sx: float, sy: float) -> np.ndarray:
    matrix = np.float32([[1.0, 0.0, sx], [0.0, 1.0, sy]])
    return cv2.warpAffine(channel, matrix, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def chroma_outside(img: np.ndarray, amount: float) -> np.ndarray:
    b, g, r = cv2.split(img)
    r2 = shift_channel(r, amount, amount * 0.6)
    b2 = shift_channel(b, -amount, -amount * 0.6)
    split = cv2.merge([b2, g, r2])
    return (split * central_f[..., None] + img * outside_f[..., None]).astype(np.uint8)


def mist_overlay(img: np.ndarray, mist: float, t: float) -> np.ndarray:
    overlay = np.zeros_like(img)
    sweep_x = W * (-0.25 + 1.5 * t)
    box1 = cv2.boxPoints(((sweep_x, H * 0.46), (W * 0.42, H * 0.58), -12.0))
    cv2.fillPoly(overlay, [box1.astype(np.int32)], (224, 238, 255))
    box2 = cv2.boxPoints(((W * 0.18, H * 0.28), (W * 0.34, H * 0.42), 8.0))
    cv2.fillPoly(overlay, [box2.astype(np.int32)], (190, 218, 255))
    overlay = fast_blur(overlay, 80.0)
    return cv2.addWeighted(img, 1.0, overlay, mist, 0.0)


class Particle:
    def __init__(self, rng: random.Random, index: int, size: float):
        self.x = rng.uniform(-80, W + 80)
        self.y = rng.uniform(H * 0.18, H * 1.06)
        self.vx = rng.uniform(-20, 20)
        self.vy = rng.uniform(-32, -10)
        self.size = rng.uniform(4, size)
        self.alpha = rng.uniform(0.30, 0.60)
        self.petal = rng.random() < 0.34
        self.phase = rng.uniform(0.0, 1.0)
        self.spin = rng.uniform(-28, 28)
        self.index = index
        if index % 3 == 0:
            self.color = (210, 228, 255)
        elif index % 3 == 1:
            self.color = (180, 210, 245)
        else:
            self.color = (235, 225, 240)


def make_particles(n: int, seed: int, size: float) -> list[Particle]:
    return [Particle(random.Random(seed + k), k, size) for k in range(n)]


def particles_overlay(img: np.ndarray, particles: list[Particle], alpha_scale: float, t: float) -> np.ndarray:
    sec = t * 10.0
    overlay = np.zeros_like(img)
    for p in particles:
        u = (p.phase + t) % 1.0
        life = smoothstep(0.0, 0.18, u) * smoothstep(1.0, 0.82, u)
        x = p.x + p.vx * sec + 12.0 * math.sin(2.0 * math.pi * u + p.phase)
        y = p.y + p.vy * sec
        xi, yi = int(x), int(y)
        if not (0 <= xi < W and 0 <= yi < H) or central_mask[yi, xi] > 128:
            continue
        alpha = p.alpha * life * alpha_scale
        color = tuple(int(c * alpha) for c in p.color)
        if p.petal:
            cv2.ellipse(
                overlay, (xi, yi), (int(p.size), max(3, int(p.size * 0.42))),
                p.spin * u, 0, 360, color, -1, cv2.LINE_AA,
            )
        else:
            cv2.circle(overlay, (xi, yi), int(p.size * 0.72), color, -1, cv2.LINE_AA)
    overlay = fast_blur(overlay, 1.2)
    return cv2.addWeighted(img, 1.0, overlay, 0.55, 0.0)


def streak_overlay(img: np.ndarray, halo_a: float, core_a: float, t: float, streak_count: int) -> np.ndarray:
    halo = np.zeros_like(img)
    core = np.zeros_like(img)
    streaks = [
        (W * (0.20 + 0.12 * t), H * 0.30, W * 0.36, -20.0, (120, 205, 255)),
        (W * (0.80 - 0.10 * t), H * 0.72, W * 0.32, 14.0, (210, 160, 255)),
        (W * (0.58 - 0.08 * t), H * 0.18, W * 0.28, -34.0, (180, 230, 255)),
    ]
    for cx, cy, length, angle, color in streaks[:streak_count]:
        rad = math.radians(angle)
        dx = math.cos(rad) * length / 2.0
        dy = math.sin(rad) * length / 2.0
        p1 = (int(cx - dx), int(cy - dy))
        p2 = (int(cx + dx), int(cy + dy))
        cv2.line(halo, p1, p2, color, 26, cv2.LINE_AA)
        cv2.line(core, p1, p2, (255, 255, 255), 5, cv2.LINE_AA)
    halo = fast_blur(halo, 16.0)
    core = fast_blur(core, 3.0)
    halo = (halo * outside_f[..., None]).astype(np.uint8)
    core = (core * outside_f[..., None]).astype(np.uint8)
    img = cv2.addWeighted(img, 1.0, halo, halo_a, 0.0)
    return cv2.addWeighted(img, 1.0, core, core_a, 0.0)


PRESETS = {
    "drift-head-1000k": {
        "file": "character__5-motion-drift-head-wave-1000k__10s-hevc.mp4",
        "wave": 9.2, "midWave": 4.0, "headWave": 3.2, "chroma": 3.0, "mist": 0.33,
        "zoom": 0.005, "rot": 0.45, "dx": 4.0, "dy": 2.2, "ripple": 2.0,
        "particles": make_particles(50, 1102, 12), "particleAlpha": 0.62,
        "halo": 0.34, "core": 0.38, "streaks": 3, "phase": 1.7,
    },
}


def render_frame(preset: dict, i: int) -> np.ndarray:
    t, amp = timing(i)
    if amp <= 0.001:
        return base.copy()
    img = character_motion(base, preset, t, amp)
    img = background_wave(img, preset, t, amp)
    img = chroma_outside(img, preset["chroma"] * amp)
    img = mist_overlay(img, preset["mist"] * amp, t)
    img = particles_overlay(img, preset["particles"], preset["particleAlpha"] * amp, t)
    img = streak_overlay(img, preset["halo"] * amp, preset["core"] * amp, t, preset["streaks"])
    return img


def pilot() -> None:
    sample = [0, 10, 30, 75, 150, 225, 270, 299]
    sheets = []
    for name, preset in PRESETS.items():
        thumbs = []
        for idx in sample:
            frame = render_frame(preset, idx)
            thumb = cv2.resize(frame, (384, 216), interpolation=cv2.INTER_AREA)
            cv2.putText(thumb, f"{name} f{idx}", (10, 28), cv2.FONT_HERSHEY_SIMPLEX,
                        0.7, (255, 255, 255), 2, cv2.LINE_AA)
            thumbs.append(thumb)
        sheets.append(np.vstack([np.hstack(thumbs[:4]), np.hstack(thumbs[4:])]))
    imwrite_unicode(WORK / "motion-pilot.jpg", np.hstack(sheets))


def encode_scheme(preset: dict, out_path: Path) -> None:
    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", "30",
        "-i", "-", "-i", str(SOURCE),
        "-map", "0:v:0", "-map", "1:a:0?",
        "-c:v", "hevc_nvenc",
        "-preset", "p7", "-tune", "hq", "-rc", "cbr", "-rc-lookahead", "32",
        "-b:v", "1000k", "-maxrate", "1100k", "-bufsize", "1100k", "-cbr_padding", "1",
        "-spatial-aq", "1", "-tag:v", "hvc1",
        "-pix_fmt", "yuv420p",
        "-color_range", "tv", "-colorspace", "bt709",
        "-color_primaries", "bt709", "-color_trc", "bt709",
        "-c:a", "copy",
        str(out_path),
    ]
    log_path = WORK / f"{out_path.stem}.ffmpeg.log"
    log_file = log_path.open("w", encoding="utf-8", errors="ignore")
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=log_file, stderr=log_file,
                            creationflags=0x08000000)
    try:
        for i in range(N):
            frame = render_frame(preset, i)
            if frame.shape[0] != H or frame.shape[1] != W:
                raise RuntimeError(f"bad frame size: {out_path.name}")
            proc.stdin.write(frame.tobytes())
        proc.stdin.close()
        rc = proc.wait()
    finally:
        log_file.close()
    if rc != 0:
        raise RuntimeError(f"ffmpeg failed: {out_path.name}, see {log_path}")


def render() -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    for preset in PRESETS.values():
        encode_scheme(preset, ROOT / preset["file"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["pilot", "render"])
    args = parser.parse_args()
    if args.mode == "pilot":
        pilot()
    else:
        render()
