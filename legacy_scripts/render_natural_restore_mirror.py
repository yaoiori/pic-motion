from pathlib import Path
import subprocess, math, json, shutil
from PIL import Image
import numpy as np

SRC = Path(r'J:\壁纸大全\wallpaper effects')
OUT = SRC / 'animated-wallpaper-strengthened-natural-restore-mirror'
BUILD = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build')
FRAMES = BUILD / 'frames-natural-restore-mirror'
OUT.mkdir(parents=True, exist_ok=True)
FRAMES.mkdir(parents=True, exist_ok=True)

FPS = 30
DURATION = 8  # 质量优先，不卡 10 秒；速度比旧版略快，结尾留清楚还原段
FRAMES_COUNT = FPS * DURATION
TARGET_BITRATE = '1000k'

VARIANTS = [
    ('A-natural-restore', 'A 原始块状汇聚：前段稍快，结尾用原图交叉淡化自然还原'),
    ('B-natural-slow-landing', 'B 慢速落地：中段回收更稳，结尾完整原图稳定段更长'),
    ('C-natural-arc-landing', 'C 弧线偏移：保留弧线动感，结尾弧线和残影同步归零后还原'),
]


def source_image():
    files = []
    for ext in ('.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff', '.avif'):
        files.extend(SRC.glob(f'*{ext}'))
    files = [p for p in files if p.parent == SRC]
    for p in files:
        if '微信图片_20241011190735' in p.name:
            return p
    return sorted(files)[0]


def run(cmd):
    print('+', ' '.join(str(x) for x in cmd), flush=True)
    subprocess.run([str(x) for x in cmd], check=True)


def safe_size(w, h):
    ratio = min(1920 / w, 1080 / h, 1.0)
    return int(round(w * ratio / 2) * 2), int(round(h * ratio / 2) * 2)


def load_arr(im):
    return np.asarray(im.convert('RGB')).astype(np.float32)


def motion_curve(p, variant):
    # 0=碎片动画，1=完整原图。前 55% 较快汇聚，后 45% 自然回收并落地。
    if variant == 'B-natural-slow-landing':
        return min(1.0, p / 0.48) ** 0.72
    if variant == 'C-natural-arc-landing':
        return min(1.0, p / 0.52) ** 0.8
    return min(1.0, p / 0.55) ** 0.78


def restore_weight(p):
    # 最后 22% 完全用原图交叉淡化，避免残影、暗背景、模糊块残留。
    start = 1 - 0.22
    if p <= start:
        return 0.0
    return (p - start) / (1 - start)


def blocks_assemble(base, p, size, variant):
    W, H = size
    m = motion_curve(p, variant)
    out = np.zeros((H, W, 3), dtype=np.float32) + np.array([10, 18, 30])
    cols, rows = 18, 10

    for yy in range(rows):
        for xx in range(cols):
            delay = ((xx * 11 + yy * 7) % 10) / 10 * 0.82
            local = np.clip((m - delay) / 0.28, 0, 1)
            x0, x1 = int(xx * W / cols), int((xx + 1) * W / cols)
            y0, y1 = int(yy * H / rows), int((yy + 1) * H / rows)
            if variant == 'C-natural-arc-landing':
                ang = 2 * math.pi * p + xx * 0.35
                dx = int((1 - local) * math.cos(ang) * W * 0.05)
                dy = int((1 - local) * math.sin(ang) * H * 0.04)
            else:
                dx = int((1 - local) * ((xx % 2) * 2 - 1) * W * 0.045)
                dy = int((1 - local) * ((yy % 2) * 2 - 1) * H * 0.035)
            block = base[y0:y1, x0:x1]
            shifted = np.roll(np.roll(block, dx, axis=1), dy, axis=0)
            alpha = 0.22 + 0.78 * local
            out[y0:y1, x0:x1] = out[y0:y1, x0:x1] * (1 - alpha) + shifted * alpha
    return out


def add_ghost(arr, p, variant):
    # 残影只存在于中段；进入还原段后残影权重逐步归零。
    ghost_alpha = (0.10 if variant == 'B-natural-slow-landing' else 0.13)
    ghost_alpha *= (1 - restore_weight(p))
    if ghost_alpha <= 0.01:
        return arr
    shift_x = int(14 * math.sin(2 * math.pi * p))
    shifted = np.roll(arr, shift_x, axis=1)
    return arr * (1 - ghost_alpha) + shifted * ghost_alpha


def vignette(arr, W, H, strength=1.0):
    yy, xx = np.mgrid[0:H, 0:W]
    u, v = xx / W, yy / H
    r = np.sqrt(((u - 0.5) * W / H) ** 2 + (v - 0.5) ** 2)
    dark = np.clip((r - 0.55) / 0.45, 0, 1)
    arr[..., 0] *= 1 - dark * 0.22 * strength
    arr[..., 1] *= 1 - dark * 0.22 * strength
    arr[..., 2] *= 1 - dark * 0.18 * strength
    return arr


def render_frame(base, variant, p, size):
    animated = blocks_assemble(base, p, size, variant)
    animated = add_ghost(animated, p, variant)
    animated = vignette(animated, size[0], size[1], strength=1.0)

    w = restore_weight(p)
    if w <= 0.0:
        return Image.fromarray(np.clip(animated, 0, 255).astype(np.uint8), 'RGB')
    if w >= 1.0:
        # 尾帧直接清原图：不套暗角、残影或任何偏移。
        return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), 'RGB')

    clean = vignette(base.copy(), size[0], size[1], strength=w)
    mixed = animated * (1 - w) + clean * w
    return Image.fromarray(np.clip(mixed, 0, 255).astype(np.uint8), 'RGB')


def render_variant(name, desc, base, size):
    frame_dir = FRAMES / name
    if frame_dir.exists():
        shutil.rmtree(frame_dir)
    frame_dir.mkdir(parents=True)

    for n in range(FRAMES_COUNT):
        p = n / FRAMES_COUNT
        frame = render_frame(base, name, p, size)
        frame.save(frame_dir / f'frame_{n:04d}.png', compress_level=1)

    mp4 = OUT / f'character__{name}__{DURATION}s-1000k.mp4'
    run([
        'ffmpeg', '-y', '-framerate', str(FPS), '-i', str(frame_dir / 'frame_%04d.png'),
        '-f', 'lavfi', '-i', 'anullsrc=channel_layout=stereo:sample_rate=48000',
        '-c:v', 'libx264', '-preset', 'medium', '-b:v', TARGET_BITRATE, '-maxrate', '1200k', '-bufsize', '2000k',
        '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '64k', '-shortest', '-movflags', '+faststart', str(mp4)
    ])
    shutil.rmtree(frame_dir, ignore_errors=True)

    if not mp4.exists() or mp4.stat().st_size < 10240:
        raise RuntimeError(f'output missing or too small: {mp4}')

    cmd = ['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
           'stream=width,height,nb_frames,avg_frame_rate,codec_name', '-show_entries',
           'format=duration,bit_rate,format_name', '-of', 'json', str(mp4)]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    meta = json.loads(res.stdout)
    stream = meta.get('streams', [{}])[0]
    if int(stream.get('nb_frames', '0')) != FRAMES_COUNT:
        raise RuntimeError(f'frame count mismatch: {stream.get("nb_frames")} != {FRAMES_COUNT}')
    return {'file': mp4.name, 'desc': desc, 'meta': meta,
            'size_mb': round(mp4.stat().st_size / 1024 / 1024, 2)}


def main():
    src = source_image()
    im0 = Image.open(src).convert('RGB')
    size = safe_size(im0.size[0], im0.size[1])
    base = load_arr(im0.resize(size, Image.Resampling.LANCZOS))
    results = [render_variant(name, desc, base, size) for name, desc in VARIANTS]
    (BUILD / 'render-result-natural-restore-mirror.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
