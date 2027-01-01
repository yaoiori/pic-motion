from pathlib import Path
import subprocess, math, json, shutil
from PIL import Image, ImageDraw, ImageFilter
import numpy as np

SRC = Path(r'J:\壁纸大全\wallpaper effects')
OUT = SRC / 'animated-wallpaper-shatter-restore-cycle-v2-slow-out-fast-back'
BUILD = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build')
FRAMES = BUILD / 'frames-shatter-restore-cycle-v2'
OUT.mkdir(parents=True, exist_ok=True)
FRAMES.mkdir(parents=True, exist_ok=True)

FPS = 30
DURATION = 7.5
FRAMES_COUNT = int(FPS * DURATION)
TARGET_BITRATE = '1000k'

# 完整周期：清晰停留 -> 碎裂外散/失焦 -> 峰值短暂停留 -> 吸附回流 -> 自然清晰停留。
HOLD_START = 0.50
OUT_TIME = 3.60
PEAK_HOLD = 0.25
BACK_TIME = 2.65
HOLD_END = 0.50

VARIANTS = [
    ('A-slow-out-fast-arc-back', '缓慢径向消散，快速弧线吸附回流'),
    ('B-slow-drift-fast-depth-back', '缓慢景深漂流消散，快速风向回收并提前恢复清晰'),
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


def clamp01(x):
    return max(0.0, min(1.0, x))


def ease_out_cubic(x):
    x = clamp01(x)
    return 1 - (1 - x) ** 3


def ease_in_out_cubic(x):
    x = clamp01(x)
    if x < 0.5:
        return 4 * x * x * x
    return 1 - ((-2 * x + 2) ** 3) / 2


def smoothstep(x):
    x = clamp01(x)
    return x * x * (3 - 2 * x)


def timeline(t):
    """返回全局碎裂量 q、回流进度 r 和阶段名。q=0 表示完整原图。"""
    out_end = HOLD_START + OUT_TIME
    peak_end = out_end + PEAK_HOLD
    back_end = peak_end + BACK_TIME

    if t <= HOLD_START:
        return 0.0, 0.0, 'hold-start'
    if t <= out_end:
        # 前段慢、中段逐渐加速，避免一开始就把画面打乱。
        u = ease_in_out_cubic((t - HOLD_START) / OUT_TIME)
        return u, 0.0, 'shatter-out'
    if t <= peak_end:
        return 1.0, 0.0, 'peak'
    if t <= back_end:
        r = clamp01((t - peak_end) / BACK_TIME)
        # 回流整体比碎裂短，单块仍保留少量错峰；末段由短交叉淡化兜底。
        a = ease_out_cubic(r)
        return 1.0 - a, r, 'gather-back'
    return 0.0, 1.0, 'hold-end'


def build_blocks(W, H, cols=20, rows=12, seed=1024):
    rng = np.random.default_rng(seed)
    cx, cy = W / 2, H / 2
    max_radius = math.hypot(cx, cy)
    blocks = []

    for yy in range(rows):
        for xx in range(cols):
            x0 = int(xx * W / cols)
            x1 = int((xx + 1) * W / cols)
            y0 = int(yy * H / rows)
            y1 = int((yy + 1) * H / rows)
            bx = (x0 + x1) / 2
            by = (y0 + y1) / 2
            vx, vy = bx - cx, by - cy
            dist = math.hypot(vx, vy) + 1e-6
            nx, ny = vx / dist, vy / dist
            center_dist = min(1.0, dist / max_radius)
            depth = float(rng.uniform(0.65, 1.45))
            depth_norm = clamp01((depth - 0.65) / 0.8)
            grid_hash = ((xx * 13 + yy * 7) % 17) / 17.0

            # 外散和回流使用不同的错峰，避免只是把同一段动画倒放。
            out_delay = 0.10 * center_dist + float(rng.uniform(0.0, 0.05))
            gather_delay_a = 0.03 + 0.14 * grid_hash + 0.03 * (1 - center_dist)
            gather_delay_b = 0.03 + 0.12 * depth_norm + 0.06 * grid_hash

            blocks.append({
                'box': (x0, y0, x1, y1),
                'cx': bx, 'cy': by, 'nx': nx, 'ny': ny,
                'depth': depth,
                'center_dist': center_dist,
                'out_delay': out_delay,
                'gather_delay_a': gather_delay_a,
                'gather_delay_b': gather_delay_b,
                'spin': float(rng.uniform(-0.18, 0.18)),
                'phase': float(rng.uniform(0, math.tau)),
            })
    return blocks


def block_scatter(b, variant, mode, u_or_r):
    if mode in ('hold-start', 'hold-end'):
        return 0.0
    if mode == 'peak':
        return 1.0

    if mode == 'shatter-out':
        d = b['out_delay']
        return ease_out_cubic((u_or_r - d) / max(0.001, 1 - d))

    # gather-back：a 是归位进度，s 是剩余碎裂量。
    d = b['gather_delay_a'] if variant.startswith('A') else b['gather_delay_b']
    a = ease_out_cubic((u_or_r - d) / max(0.001, 1 - d))
    return 1.0 - a


def render_frame(base_img, blur_img, blocks, variant, t, size):
    W, H = size
    q, r, mode, = timeline(t)

    # 首尾停留段直接返回原图，杜绝暗角、粒子、块偏移或编码误差造成的尾帧残留。
    if mode in ('hold-start', 'hold-end') and q <= 0.001:
        return base_img.copy()

    # 回流末段只保留短交叉淡化，避免画面长时间模糊后才拼回。
    clean_mix = 0.0
    if mode == 'gather-back':
        clean_mix = smoothstep((r - 0.82) / 0.18)
    if clean_mix >= 1.0:
        return base_img.copy()

    # 缝隙由当前进度对应的模糊原图兜底，避免黑空洞或规则黑网格。
    gap_blur_amount = min(1.0, q * 0.95)
    canvas = Image.blend(base_img, blur_img, gap_blur_amount)
    dark_base = Image.new('RGB', size, (5, 9, 18))
    canvas = Image.blend(canvas, dark_base, (0.26 if variant.startswith('A') else 0.31) * q)

    overlay_layer = Image.new('RGBA', size, (0, 0, 0, 0))
    overlay = ImageDraw.Draw(overlay_layer)

    max_dist = min(W, H) * (0.15 if variant.startswith('A') else 0.19)

    for b in blocks:
        s = block_scatter(b, variant, mode, r if mode == 'gather-back' else q)
        if s <= 0.001:
            block = base_img.crop(b['box'])
            x0, y0, _, _ = b['box']
            canvas.paste(block, (x0, y0))
            continue

        depth = b['depth']
        travel = 0.12 + 0.88 * (b['center_dist'] ** 1.25)
        wobble_x = math.sin(t * 1.7 + b['phase']) * 6 * s * travel
        wobble_y = math.cos(t * 1.35 + b['phase']) * 5 * s * travel

        if variant.startswith('B'):
            wind_x = W * 0.038 * s * s * (0.35 + 0.65 * b['center_dist'])
            wind_y = H * 0.014 * s * (0.35 + 0.65 * b['center_dist'])
            dx = b['nx'] * max_dist * depth * s * travel + wind_x + wobble_x
            dy = b['ny'] * max_dist * 0.72 * depth * s * travel + wind_y + wobble_y
            scale = 1.0 - 0.055 * s * depth
            rotation = b['spin'] * 11.0 * s
        else:
            tangent_x = -b['ny'] * b['spin'] * max_dist * s * travel
            tangent_y = b['nx'] * b['spin'] * max_dist * s * travel
            dx = b['nx'] * max_dist * (0.75 + 0.35 * depth) * s * travel + tangent_x + wobble_x
            dy = b['ny'] * max_dist * 0.72 * (0.75 + 0.35 * depth) * s * travel + tangent_y + wobble_y
            scale = 1.0 - 0.035 * s * depth
            rotation = b['spin'] * 8.0 * s

        # 回流时清晰度恢复快于位移：碎片还在归位途中，模糊就先快速退掉。
        blur_s = s ** 1.6 if mode == 'gather-back' else s
        box = b['box']
        sharp = base_img.crop(box)
        blurred = blur_img.crop(box)
        blur_mix = min(1.0, blur_s * (0.78 + 0.22 * depth))
        block = Image.blend(sharp, blurred, blur_mix)

        arr = np.asarray(block).astype(np.float32)
        darken = 1.0 - (0.07 if variant.startswith('A') else 0.10) * blur_s
        arr *= darken
        block = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), 'RGB').convert('RGBA')

        w = max(1, int((box[2] - box[0]) * scale))
        h = max(1, int((box[3] - box[1]) * scale))
        if (w, h) != block.size:
            block = block.resize((w, h), Image.Resampling.LANCZOS)

        if variant.startswith('A') and s > 0.22:
            edge = ImageDraw.Draw(block)
            edge_alpha = int(68 * s * (1.0 - 0.35 * clean_mix))
            edge.rectangle(
                (0, 0, block.width - 1, block.height - 1),
                outline=(155, 220, 255, edge_alpha),
                width=1,
            )

        if abs(rotation) > 0.05:
            block = block.rotate(rotation, resample=Image.Resampling.BICUBIC, expand=True)

        rw, rh = block.size
        px = int(b['cx'] + dx - rw / 2)
        py = int(b['cy'] + dy - rh / 2)
        canvas.paste(block, (px, py), block)

    if variant.startswith('B') and q > 0.01:
        rng = np.random.default_rng(91)
        for i in range(42):
            speed = 0.35 + (i % 7) * 0.08
            x = (rng.uniform(0, W) + t * W * 0.018 * speed) % W
            y = (rng.uniform(0, H) - t * H * 0.026 * speed) % H
            radius = 2 + (i % 4) * 2.2
            alpha = int(70 * q * (0.35 + 0.65 * ((i * 17) % 10) / 10))
            color = [(160, 220, 255), (255, 214, 238), (255, 238, 190)][i % 3]
            overlay.ellipse((x - radius, y - radius, x + radius, y + radius), fill=(*color, alpha))

    # 暗角只跟随碎裂量；回流结束时必须完全退出。
    if q > 0.001:
        yy, xx = np.mgrid[0:H, 0:W]
        u, v = xx / W, yy / H
        radius = np.sqrt(((u - 0.5) * W / H) ** 2 + (v - 0.5) ** 2)
        dark = np.clip((radius - 0.55) / 0.48, 0, 1) * (0.26 * q)
        arr = np.asarray(canvas).astype(np.float32)
        arr[..., 0] *= 1 - dark
        arr[..., 1] *= 1 - dark
        arr[..., 2] *= 1 - dark * 0.82
        canvas = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), 'RGB')

    composed = Image.alpha_composite(canvas.convert('RGBA'), overlay_layer).convert('RGB')
    if clean_mix > 0:
        composed = Image.blend(composed, base_img, clean_mix)
    return composed


def render_variant(name, desc, base_img, blur_img, blocks, size):
    frame_dir = FRAMES / name
    if frame_dir.exists():
        shutil.rmtree(frame_dir)
    frame_dir.mkdir(parents=True)

    for n in range(FRAMES_COUNT):
        t = n / FPS
        frame = render_frame(base_img, blur_img, blocks, name, t, size)
        frame.save(frame_dir / f'frame_{n:04d}.png', compress_level=1)

    mp4 = OUT / f'character__{name}__{DURATION:g}s-1000k.mp4'
    run([
        'ffmpeg', '-y', '-framerate', str(FPS), '-i', str(frame_dir / 'frame_%04d.png'),
        '-f', 'lavfi', '-i', 'anullsrc=channel_layout=stereo:sample_rate=48000',
        '-c:v', 'libx264', '-preset', 'medium', '-b:v', TARGET_BITRATE,
        '-maxrate', '1400k', '-bufsize', '2200k',
        '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '64k',
        '-shortest', '-movflags', '+faststart', str(mp4)
    ])
    shutil.rmtree(frame_dir, ignore_errors=True)

    if not mp4.exists() or mp4.stat().st_size < 10240:
        raise RuntimeError(f'output missing or too small: {mp4}')

    cmd = [
        'ffprobe', '-v', 'error', '-select_streams', 'v:0',
        '-show_entries', 'stream=width,height,nb_frames,avg_frame_rate,codec_name',
        '-show_entries', 'format=duration,bit_rate,format_name',
        '-of', 'json', str(mp4)
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    meta = json.loads(res.stdout)
    stream = meta.get('streams', [{}])[0]
    if int(stream.get('nb_frames', '0')) != FRAMES_COUNT:
        raise RuntimeError(f'frame count mismatch: {stream.get("nb_frames")} != {FRAMES_COUNT}')

    return {
        'file': mp4.name,
        'desc': desc,
        'meta': meta,
        'size_mb': round(mp4.stat().st_size / 1024 / 1024, 2),
    }


def main():
    src = source_image()
    im0 = Image.open(src).convert('RGB')
    size = safe_size(im0.size[0], im0.size[1])
    base_img = im0.resize(size, Image.Resampling.LANCZOS)
    blur_img = base_img.filter(ImageFilter.GaussianBlur(radius=12))
    blocks = build_blocks(*size)

    results = [render_variant(name, desc, base_img, blur_img, blocks, size)
               for name, desc in VARIANTS]
    (BUILD / 'render-result-shatter-restore-cycle-v2.json').write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
