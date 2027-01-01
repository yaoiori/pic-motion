from pathlib import Path
import subprocess, math, json, shutil, sys
from PIL import Image, ImageDraw, ImageFilter
import numpy as np

SRC = Path(r'J:\壁纸大全\wallpaper effects')
OUT = SRC / 'animated-wallpaper-particle'
BUILD = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build')
FRAMES = BUILD / 'frames-particle'
OUT.mkdir(parents=True, exist_ok=True)
FRAMES.mkdir(parents=True, exist_ok=True)
FPS = 30
DURATION = 8
FRAMES_COUNT = FPS * DURATION


def source_image():
    files = []
    for ext in ('.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff', '.avif'):
        files.extend(SRC.glob(f'*{ext}'))
    files = [p for p in files if p.parent == SRC]
    return sorted(files)[1]  # Wukong sample for a stronger action wallpaper.


def run(cmd):
    print('+', ' '.join(str(x) for x in cmd), flush=True)
    subprocess.run([str(x) for x in cmd], check=True)


def safe_size(w, h, max_w=1920, max_h=1200):
    ratio = min(max_w / w, max_h / h, 1.0)
    return int(round(w * ratio / 2) * 2), int(round(h * ratio / 2) * 2)


def ease_in_out(x):
    return 0.5 - 0.5 * math.cos(math.pi * x)


_PARTICLE_STATIC_CACHE = {"key": None, "data": None}


def particle_static(base_arr, W, H, cell_count):
    """粒子脚本中不随帧变化的网格、模糊底图和随机起点只计算一次。"""
    key = (id(base_arr), W, H, cell_count, base_arr.shape, base_arr.dtype.str)
    cache = _PARTICLE_STATIC_CACHE
    if cache["key"] == key and cache["data"] is not None and cache["data"]["base"] is base_arr:
        return cache["data"]

    yy, xx = np.mgrid[0:H, 0:W]
    u, v = xx / W, yy / H
    r = np.sqrt(((u - 0.5) * W / H) ** 2 + (v - 0.5) ** 2)
    bg = 18 + 34 * np.clip(1 - r, 0, 1)
    bg_canvas = np.zeros((H, W, 3), dtype=np.float32)
    bg_canvas[..., 0] += bg * 0.75
    bg_canvas[..., 1] += bg * 0.95
    bg_canvas[..., 2] += bg * 1.25

    img = Image.fromarray(np.clip(base_arr, 0, 255).astype(np.uint8), 'RGB')
    img = img.filter(ImageFilter.GaussianBlur(radius=2)).resize((W, H), Image.Resampling.LANCZOS)
    img_arr = np.asarray(img).astype(np.float32)

    # 起点随机序列只由固定种子和格子序号决定，预生成后与逐帧调用顺序一致。
    rng = np.random.default_rng(13)
    start_x = np.empty(cell_count, dtype=np.float64)
    start_y = np.empty(cell_count, dtype=np.float64)
    for i in range(cell_count):
        side = i % 4
        if side == 0:
            start_x[i], start_y[i] = -0.25 * W, rng.uniform(0, H)
        elif side == 1:
            start_x[i], start_y[i] = 1.25 * W, rng.uniform(0, H)
        elif side == 2:
            start_x[i], start_y[i] = rng.uniform(0, W), -0.25 * H
        else:
            start_x[i], start_y[i] = rng.uniform(0, W), 1.25 * H

    data = {
        "base": base_arr,
        "bg_canvas": bg_canvas,
        "img_arr": img_arr,
        "v": v,
        "r": r,
        "start_x": start_x,
        "start_y": start_y,
    }
    cache["key"] = key
    cache["data"] = data
    return data


def make_frame(base_arr, cell_colors, cell_targets, t, size):
    W, H = size
    T = DURATION
    static = particle_static(base_arr, W, H, len(cell_colors))

    # Loop phase: 0 -> 1 -> 0 gives assemble and dissolve while staying seamless.
    cycle = 0.5 - 0.5 * math.cos(2 * math.pi * t / T)
    assemble = ease_in_out(cycle)

    canvas = static["bg_canvas"].copy()
    img_arr = static["img_arr"]
    v = static["v"]
    r = static["r"]

    # Dissolved/detached blocks: sample target image patches and place them along flight paths.
    cell_w, cell_h = 26, 26
    for i, (color, tx, ty) in enumerate(zip(cell_colors, cell_targets[0], cell_targets[1])):
        p = assemble
        sx, sy = static["start_x"][i], static["start_y"][i]

        x = sx * (1 - p) + tx * p
        y = sy * (1 - p) + ty * p
        # Arc offset perpendicular to travel.
        dx, dy = tx - sx, ty - sy
        length = math.hypot(dx, dy) + 1e-6
        nx, ny = -dy / length, dx / length
        bend = math.sin(math.pi * p) * (45 + 30 * (i % 5))
        x += nx * bend
        y += ny * bend

        size_k = 0.35 + 0.65 * p
        cw, ch = int(cell_w * size_k), int(cell_h * size_k)
        xi, yi = int(x - cw / 2), int(y - ch / 2)
        x0, x1 = max(0, xi), min(W, xi + cw)
        y0, y1 = max(0, yi), min(H, yi + ch)
        if x1 > x0 and y1 > y0:
            alpha = 0.35 + 0.65 * p
            canvas[y0:y1, x0:x1] = canvas[y0:y1, x0:x1] * (1 - alpha) + np.asarray(color) * alpha

    # Emerging portrait fades in from center and scans top-to-bottom.
    scan = np.clip((v - (1 - assemble) * 1.15) / 0.35, 0, 1)
    portrait_alpha = (0.15 + 0.85 * assemble) * scan
    portrait_alpha = portrait_alpha[..., None]
    canvas = canvas * (1 - portrait_alpha) + img_arr * portrait_alpha

    # Motion ghost: shifted semi-transparent copies, strongest during assemble.
    ghost_alpha = 0.12 * (1 - assemble)
    shift_x = int(18 * math.sin(2 * math.pi * t / T))
    shifted = np.roll(img_arr, shift_x, axis=1)
    canvas = canvas * (1 - ghost_alpha) + shifted * ghost_alpha

    # Scan lines and grid energy.
    scan_y = int(H * ((t / T) % 1.0))
    canvas[max(0, scan_y - 2):min(H, scan_y + 2), :] += np.array([18, 30, 42])

    # Pulse glow from center.
    pulse = 0.5 + 0.5 * math.sin(2 * math.pi * t / T)
    canvas += aura_rgb(r, pulse)

    canvas = np.clip(canvas, 0, 255).astype(np.uint8)
    return Image.fromarray(canvas, 'RGB')


def aura_rgb(r, pulse):
    strength = np.clip(1 - r * 1.2, 0, 1) * (0.12 + 0.18 * pulse)
    return np.stack([strength * 28, strength * 36, strength * 52], axis=-1)


def main():
    src = source_image()
    im0 = Image.open(src).convert('RGB')
    W, H = safe_size(im0.size[0], im0.size[1])
    base = im0.resize((W, H), Image.Resampling.LANCZOS)
    base_arr = np.asarray(base).astype(np.float32)

    # Sample block colors and target centers from a coarse grid.
    rng = np.random.default_rng(21)
    cols, rows = 18, 18
    cell_colors = []
    targets_x, targets_y = [], []
    for yy in range(rows):
        for xx in range(cols):
            tx = int((xx + 0.5) * W / cols)
            ty = int((yy + 0.5) * H / rows)
            patch = base_arr[max(0, ty - 10):ty + 10, max(0, tx - 10):tx + 10]
            color = tuple(patch.reshape(-1, 3).mean(axis=0).round().astype(int))
            cell_colors.append(color)
            targets_x.append(tx)
            targets_y.append(ty)

    frame_dir = FRAMES / 'particle'
    if frame_dir.exists():
        shutil.rmtree(frame_dir)
    frame_dir.mkdir(parents=True)

    for n in range(FRAMES_COUNT):
        t = n / FPS
        frame = make_frame(base_arr, cell_colors, (np.array(targets_x), np.array(targets_y)), t, (W, H))
        frame.save(frame_dir / f'frame_{n:04d}.png', compress_level=1)

    mp4 = OUT / 'wukong__particle-assemble.mp4'
    run([
        'ffmpeg', '-y', '-framerate', str(FPS), '-i', str(frame_dir / 'frame_%04d.png'),
        '-f', 'lavfi', '-i', 'anullsrc=channel_layout=stereo:sample_rate=48000',
        '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p',
        '-c:a', 'aac', '-shortest', '-movflags', '+faststart', str(mp4)
    ])
    shutil.rmtree(frame_dir, ignore_errors=True)

    cmd = ['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
           'stream=width,height,nb_frames,avg_frame_rate,codec_name', '-show_entries',
           'format=duration,format_name', '-of', 'json', str(mp4)]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    meta = json.loads(res.stdout)
    result = {'file': mp4.name, 'meta': meta, 'size_mb': round(mp4.stat().st_size / 1024 / 1024, 2)}
    (BUILD / 'render-result-particle.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
