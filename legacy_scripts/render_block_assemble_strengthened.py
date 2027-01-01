from pathlib import Path
import subprocess, math, json, shutil
from PIL import Image, ImageFilter
import numpy as np

SRC = Path(r'J:\壁纸大全\wallpaper effects')
OUT = SRC / 'animated-wallpaper-block-assemble-strengthened'
BUILD = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build')
FRAMES = BUILD / 'frames-block-assemble-strengthened'
OUT.mkdir(parents=True, exist_ok=True)
FRAMES.mkdir(parents=True, exist_ok=True)

FPS = 30
DURATION = 10
FRAMES_COUNT = FPS * DURATION
TARGET_BITRATE = '1000k'

VARIANTS = [
    ('A-original-strengthened', '保留原始块状汇聚动感，首尾帧完整还原'),
    # 2026-12-26 用户否定 B-clear-tail-settle（慢速收尾还原B），已从活动预设移除；共用脚本保留给 A/C。
    ('C-better-arc-and-tail', '弧线偏移和残影增强，尾帧强制归零还原'),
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


def cycle(p):
    return 0.5 - 0.5 * math.cos(2 * math.pi * p)


def vignette(arr, W, H):
    yy, xx = np.mgrid[0:H, 0:W]
    u, v = xx / W, yy / H
    r = np.sqrt(((u - 0.5) * W / H) ** 2 + (v - 0.5) ** 2)
    dark = np.clip((r - 0.55) / 0.45, 0, 1)
    arr[..., 0] *= 1 - dark * 0.25
    arr[..., 1] *= 1 - dark * 0.25
    arr[..., 2] *= 1 - dark * 0.20
    return arr


def restore_guard(p):
    # 前 12% 和后 12% 强制回到原图；中段才保留原始块状错位。
    edge = 0.12
    if p <= edge:
        return 0.0, p / edge
    if p >= 1 - edge:
        return 0.0, (1 - p) / edge
    return 1.0, 1.0


def blocks_assemble(base, p, size, variant, seed=13):
    W, H = size
    assemble = cycle(p)
    motion, tail_clear = restore_guard(p)
    out = np.zeros((H, W, 3), dtype=np.float32) + np.array([10, 18, 30])
    cols, rows = 18, 10
    rng = np.random.default_rng(seed)

    # B 版：后半段回收更慢，结尾稳定段更长；相位仍首尾为 0。
    if variant == 'B-clear-tail-settle' and p > 0.5:
        assemble = 0.5 - 0.5 * math.cos(math.pi * (1 - p) / 0.5)
    if variant == 'C-better-arc-and-tail':
        assemble = cycle(p)

    for yy in range(rows):
        for xx in range(cols):
            delay = ((xx * 11 + yy * 7) % 10) / 10
            local = np.clip((assemble - delay) / 0.35, 0, 1)
            local = local * motion + (1 - motion)
            x0, x1 = int(xx * W / cols), int((xx + 1) * W / cols)
            y0, y1 = int(yy * H / rows), int((yy + 1) * H / rows)
            if variant == 'C-better-arc-and-tail':
                ang = 2 * math.pi * p + xx * 0.35
                dx = int((1 - local) * math.cos(ang) * W * 0.055)
                dy = int((1 - local) * math.sin(ang) * H * 0.045)
            else:
                dx = int((1 - local) * ((xx % 2) * 2 - 1) * W * 0.05)
                dy = int((1 - local) * ((yy % 2) * 2 - 1) * H * 0.04)
            block = base[y0:y1, x0:x1]
            shifted = np.roll(np.roll(block, dx, axis=1), dy, axis=0)
            alpha = 0.20 + 0.80 * local
            out[y0:y1, x0:x1] = out[y0:y1, x0:x1] * (1 - alpha) + shifted * alpha

    # 尾帧/首帧直接用原图，避免暗背景、残影或碎片残留。
    if motion == 0.0:
        out = base.copy()
    return out


def add_ghost(base, p, size, variant):
    W, H = size
    motion, _ = restore_guard(p)
    ghost_alpha = (0.10 if variant == 'B-clear-tail-settle' else 0.14) * (1 - motion)
    shift_x = int(16 * math.sin(2 * math.pi * p))
    shifted = np.roll(base, shift_x, axis=1)
    return base * (1 - ghost_alpha) + shifted * ghost_alpha


def render_frame(base, variant, p, size):
    arr = blocks_assemble(base, p, size, variant)
    arr = add_ghost(arr, p, size, variant)
    arr = vignette(arr.copy(), size[0], size[1])
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), 'RGB')


def render_variant(name, desc, base, size):
    if name == 'B-clear-tail-settle':
        raise RuntimeError('B-clear-tail-settle（慢速收尾还原B）已于 2026-12-26 被用户否定并回收，禁止重新渲染；恢复需用户明确确认。')
    frame_dir = FRAMES / name
    if frame_dir.exists():
        shutil.rmtree(frame_dir)
    frame_dir.mkdir(parents=True)

    for n in range(FRAMES_COUNT):
        p = n / FRAMES_COUNT
        frame = render_frame(base, name, p, size)
        frame.save(frame_dir / f'frame_{n:04d}.png', compress_level=1)

    mp4 = OUT / f'character__{name}__10s-1000k.mp4'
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
    (BUILD / 'render-result-block-assemble-strengthened.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
