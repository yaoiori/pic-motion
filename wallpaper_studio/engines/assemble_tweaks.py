from pathlib import Path
import subprocess, math, json, shutil
from PIL import Image, ImageDraw, ImageFilter
import numpy as np

SRC = Path(r'J:\壁纸大全\wallpaper effects')
OUT = SRC / 'animated-wallpaper-assemble-tweaks'
BUILD = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build')
FRAMES = BUILD / 'frames-assemble-tweaks'
OUT.mkdir(parents=True, exist_ok=True)
FRAMES.mkdir(parents=True, exist_ok=True)

FPS = 30
DURATION = 10
FRAMES_COUNT = FPS * DURATION
TARGET_BITRATE = '1000k'

VARIANTS = [
    ('A-full-restore', '像素汇聚：首尾完整还原原图，弧形回收'),
    ('B-glow-orbit', '像素汇聚：光粒轨道环绕，完整还原原图'),
    ('C-slow-rise', '像素汇聚：慢起慢落与轻微视差，完整还原原图'),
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


def smooth_cycle(p):
    # 0 -> 1 -> 0，最后一帧与第一帧同为 0；首尾都稳定落在原图。
    return 0.5 - 0.5 * math.cos(2 * math.pi * p)


def eased(p):
    return p * p * (3 - 2 * p)


def vignette(arr, W, H):
    yy, xx = np.mgrid[0:H, 0:W]
    u, v = xx / W, yy / H
    r = np.sqrt(((u - 0.5) * W / H) ** 2 + (v - 0.5) ** 2)
    dark = np.clip((r - 0.55) / 0.45, 0, 1)
    arr[..., 0] *= 1 - dark * 0.22
    arr[..., 1] *= 1 - dark * 0.22
    arr[..., 2] *= 1 - dark * 0.18
    return arr


def assemble_blocks(base, p, size, variant, seed=17):
    W, H = size
    q = smooth_cycle(p)
    # 首帧和尾帧强制完整原图；中段再做碎片偏移，避免尾帧残留错位。
    restore = max(1.0, min(q / 0.12, (1 - q) / 0.12, 1.0)) if p < 0.12 or p > 0.88 else 1.0
    out = base.copy()
    cols, rows = 18, 10
    rng = np.random.default_rng(seed)
    for yy in range(rows):
        for xx in range(cols):
            delay = ((xx * 11 + yy * 7) % 10) / 10
            local = np.clip((q - delay) / 0.35, 0, 1)
            local = local * restore
            x0, x1 = int(xx * W / cols), int((xx + 1) * W / cols)
            y0, y1 = int(yy * H / rows), int((yy + 1) * H / rows)
            if variant == 'A-full-restore':
                dx = int((1 - local) * ((xx % 2) * 2 - 1) * W * 0.055)
                dy = int((1 - local) * ((yy % 2) * 2 - 1) * H * 0.045)
            elif variant == 'B-glow-orbit':
                ang = 2 * math.pi * (xx / cols) + 0.6 * math.sin(2 * math.pi * p)
                radius = (1 - local) * min(W, H) * 0.10
                dx = int(math.cos(ang) * radius)
                dy = int(math.sin(ang) * radius * 0.7)
            else:
                dx = int((1 - local) * math.sin(2 * math.pi * p + yy * 0.35) * W * 0.025)
                dy = int((1 - local) * (0.035 + 0.018 * math.sin(2 * math.pi * p + xx * 0.25)) * H)
            block = base[y0:y1, x0:x1]
            shifted = np.roll(np.roll(block, dx, axis=1), dy, axis=0)
            alpha = 0.18 + 0.82 * local
            out[y0:y1, x0:x1] = out[y0:y1, x0:x1] * (1 - alpha) + shifted * alpha
    return out


def add_overlay(base, p, size, variant):
    W, H = size
    frame = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), 'RGB')
    overlay = Image.new('RGBA', size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    q = smooth_cycle(p)
    if variant == 'B-glow-orbit':
        cx, cy = W * 0.5, H * 0.52
        rng = np.random.default_rng(31)
        for i in range(72):
            ang = 2 * math.pi * p + i * 2 * math.pi / 72
            radius = min(W, H) * (0.24 + 0.16 * ((i * 13) % 10) / 10)
            x = cx + math.cos(ang) * radius
            y = cy + math.sin(ang) * radius * 0.72
            r = 1.4 + (i % 3)
            alpha = int(70 + 110 * (1 - q))
            color = [(170, 225, 255), (255, 220, 245), (255, 242, 196)][i % 3]
            d.ellipse((x - r, y - r, x + r, y + r), fill=(*color, alpha))
    elif variant == 'C-slow-rise':
        rng = np.random.default_rng(41)
        for i in range(42):
            x = int((i * 97) % W)
            y = int(H - ((p * 1.15 + i / 42) % 1) * H)
            r = 1 + (i % 3) * 0.8
            alpha = int(45 + 65 * (1 - q))
            d.ellipse((x - r, y - r, x + r, y + r), fill=(210, 235, 255, alpha))
    frame = Image.alpha_composite(frame.convert('RGBA'), overlay).convert('RGB')
    if variant == 'C-slow-rise':
        frame = frame.filter(ImageFilter.GaussianBlur(radius=0.6))
    return np.asarray(frame).astype(np.float32)


def render_frame(base, variant, p, size):
    arr = assemble_blocks(base, p, size, variant)
    arr = add_overlay(arr, p, size, variant)
    arr = vignette(arr.copy(), size[0], size[1])
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), 'RGB')


def render_variant(name, desc, base, size):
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
    (BUILD / 'render-result-assemble-tweaks.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
