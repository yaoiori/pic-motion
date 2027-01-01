from pathlib import Path
import subprocess, math, json, shutil
from PIL import Image, ImageDraw, ImageFilter, ImageChops
import numpy as np

SRC = Path(r'J:\壁纸大全\wallpaper effects')
OUT = SRC / 'animated-wallpaper-six-variants'
BUILD = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build')
FRAMES = BUILD / 'frames-six-variants'
OUT.mkdir(parents=True, exist_ok=True)
FRAMES.mkdir(parents=True, exist_ok=True)

FPS = 30
DURATION = 10
FRAMES_COUNT = FPS * DURATION
TARGET_BITRATE = '1000k'

VARIANTS = [
    ('1-block-assemble', '像素碎片弧形汇聚/消散'),
    ('2-radial-shatter', '中心径向碎片扩散与回收'),
    ('3-petal-particles', '花瓣与光粒环绕漂浮'),
    ('4-mirror-puzzle', '镜像切片拼图开合'),
    ('5-fluid-waves', '流体波纹与色散扭曲'),
    ('6-cinematic-punch', '电影镜头冲击、辉光与速度残影'),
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


_VIGNETTE_FACTOR_CACHE = {}


def vignette_factor(W, H):
    """暗角只依赖尺寸，整个渲染任务预计算一次。"""
    key = (W, H)
    factor = _VIGNETTE_FACTOR_CACHE.get(key)
    if factor is None:
        yy, xx = np.mgrid[0:H, 0:W]
        u, v = xx / W, yy / H
        r = np.sqrt(((u - 0.5) * W / H) ** 2 + (v - 0.5) ** 2)
        dark = np.clip((r - 0.55) / 0.45, 0, 1)
        factor = np.empty((H, W, 3), dtype=np.float32)
        factor[..., 0] = 1 - dark * 0.25
        factor[..., 1] = 1 - dark * 0.25
        factor[..., 2] = 1 - dark * 0.20
        _VIGNETTE_FACTOR_CACHE[key] = factor
    return factor


def vignette(arr, W, H):
    arr *= vignette_factor(W, H)
    return arr


def blocks_assemble(base, p, size, seed=13):
    W, H = size
    assemble = cycle(p)
    out = np.zeros((H, W, 3), dtype=np.float32) + np.array([10, 18, 30])
    cols, rows = 18, 10
    rng = np.random.default_rng(seed)
    for yy in range(rows):
        for xx in range(cols):
            delay = ((xx * 11 + yy * 7) % 10) / 10
            local = np.clip((assemble - delay) / 0.35, 0, 1)
            x0, x1 = int(xx * W / cols), int((xx + 1) * W / cols)
            y0, y1 = int(yy * H / rows), int((yy + 1) * H / rows)
            dx = int((1 - local) * ((xx % 2) * 2 - 1) * W * 0.05)
            dy = int((1 - local) * ((yy % 2) * 2 - 1) * H * 0.04)
            block = base[y0:y1, x0:x1]
            shifted = np.roll(np.roll(block, dx, axis=1), dy, axis=0)
            alpha = 0.20 + 0.80 * local
            out[y0:y1, x0:x1] = out[y0:y1, x0:x1] * (1 - alpha) + shifted * alpha
    return out


_RADIAL_TILE_CACHE = {"base": None, "key": None, "tiles": None}


def radial_tiles(base, W, H, cols=14, rows=8):
    """源图切块、切块尺寸和方向在逐帧动画中不变，只构建一次。"""
    key = (W, H, cols, rows, base.shape, base.dtype.str)
    cache = _RADIAL_TILE_CACHE
    if cache["base"] is base and cache["key"] == key and cache["tiles"] is not None:
        return cache["tiles"]

    base_u8 = np.clip(base, 0, 255).astype(np.uint8)
    cx, cy = W / 2, H / 2
    tiles = []
    for yy in range(rows):
        for xx in range(cols):
            x0, x1 = int(xx * W / cols), int((xx + 1) * W / cols)
            y0, y1 = int(yy * H / rows), int((yy + 1) * H / rows)
            w, h = max(1, x1 - x0), max(1, y1 - y0)
            tx, ty = (x0 + x1) / 2, (y0 + y1) / 2
            ang = math.atan2(ty - cy, tx - cx)
            layer = Image.fromarray(base_u8[y0:y1, x0:x1], 'RGB')
            # 原实现每帧都按切块自身尺寸 resize；保留这次同尺寸重采样结果。
            layer = layer.resize((w, h), Image.Resampling.LANCZOS).convert('RGBA')
            tiles.append({
                "tx": tx,
                "ty": ty,
                "w": w,
                "h": h,
                "dx": math.cos(ang),
                "dy": math.sin(ang),
                "spread": 0.18 + 0.08 * ((xx + yy) % 4),
                "layer": layer,
            })

    cache["base"] = base
    cache["key"] = key
    cache["tiles"] = tiles
    return tiles


def radial_shatter(base, p, size, seed=21):
    W, H = size
    q = cycle(p)
    canvas = Image.new('RGBA', size, (8, 12, 24, 255))
    alpha = int(45 + 180 * q)
    travel = (1 - q) * min(W, H)
    masks = {}

    # 保持历史脚本逐块 paste + alpha_composite 的像素行为；只把全屏临时层
    # 缩小为切块与画布相交的脏矩形，避免每帧 112 次全屏 RGBA 分配/合成。
    for tile in radial_tiles(base, W, H):
        dist = travel * tile["spread"]
        sx = tile["tx"] + tile["dx"] * dist
        sy = tile["ty"] + tile["dy"] * dist
        w, h = tile["w"], tile["h"]
        layer = tile["layer"]

        mask = masks.get((w, h))
        if mask is None:
            mask = Image.new('L', (w, h), alpha)
            masks[(w, h)] = mask
        layer.putalpha(mask)

        dx = int(sx - w / 2)
        dy = int(sy - h / 2)
        dx0, dy0 = max(0, dx), max(0, dy)
        dx1, dy1 = min(W, dx + w), min(H, dy + h)
        if dx1 <= dx0 or dy1 <= dy0:
            continue

        sx0, sy0 = dx0 - dx, dy0 - dy
        sx1, sy1 = sx0 + (dx1 - dx0), sy0 + (dy1 - dy0)
        piece = layer.crop((sx0, sy0, sx1, sy1))

        overlay = Image.new('RGBA', piece.size, (0, 0, 0, 0))
        overlay.paste(piece, (0, 0), piece)
        region = canvas.crop((dx0, dy0, dx1, dy1))
        merged = Image.alpha_composite(region, overlay)
        canvas.paste(merged, (dx0, dy0))

    return np.asarray(canvas.convert('RGB')).astype(np.float32)


def petal_particles(base, p, size, seed=31):
    W, H = size
    arr = base.copy()
    pulse = cycle(p)
    arr *= 0.92 + 0.16 * pulse
    overlay = Image.new('RGBA', size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    rng = np.random.default_rng(seed)
    cx, cy = W * 0.52, H * 0.50
    for i in range(72):
        phase = rng.uniform(0, 2 * math.pi)
        speed = 0.08 + 0.05 * (i % 5)
        radius = min(W, H) * (0.20 + 0.35 * ((i * 13) % 10) / 10)
        ang = phase + 2 * math.pi * speed * p
        x = cx + math.cos(ang) * radius
        y = cy + math.sin(ang) * radius * 0.72
        petal = 4 + (i % 4) * 1.4
        col = [(255, 214, 232), (196, 224, 255), (255, 238, 196), (220, 255, 240)][i % 4]
        rot = ang + math.pi / 2
        p1 = (x + math.cos(rot) * petal, y + math.sin(rot) * petal)
        p2 = (x - math.cos(rot) * petal, y - math.sin(rot) * petal)
        d.line((p1[0], p1[1], p2[0], p2[1]), fill=(*col, 120), width=3)
    return Image.alpha_composite(Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), 'RGB').convert('RGBA'), overlay).convert('RGB')


def mirror_puzzle(base, p, size):
    W, H = size
    q = cycle(p)
    tiles_x, tiles_y = 6, 3
    out = Image.new('RGB', size, (10, 16, 28))
    base_im = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), 'RGB')
    for yy in range(tiles_y):
        for xx in range(tiles_x):
            x0, x1 = int(xx * W / tiles_x), int((xx + 1) * W / tiles_x)
            y0, y1 = int(yy * H / tiles_y), int((yy + 1) * H / tiles_y)
            tile = base_im.crop((x0, y0, x1, y1))
            if xx >= tiles_x // 2:
                tile = tile.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            gap = (1 - q) * W * 0.018
            tx = int(x0 + (xx % 2 * 2 - 1) * gap)
            ty = int(y0 + (yy % 2 * 2 - 1) * gap * 0.6)
            out.paste(tile, (tx, ty))
    return np.asarray(out).astype(np.float32)


def fluid_waves(base, p, size):
    W, H = size
    yy, xx = np.mgrid[0:H, 0:W]
    u, v = xx / W, yy / H
    q = cycle(p)
    wave = np.sin(14 * v - 2 * math.pi * p + 2 * np.sin(10 * u + 2 * math.pi * p))
    dx = (wave * 8 * q).astype(np.int32)
    dy = (np.sin(12 * u + 2 * math.pi * p) * 5 * q).astype(np.int32)
    x = np.clip(xx + dx, 0, W - 1)
    y = np.clip(yy + dy, 0, H - 1)
    out = base[y, x]
    # Chromatic split, phase varying.
    shift = int(5 * q * math.sin(2 * math.pi * p))
    out[..., 0] = base[np.clip(y, 0, H - 1), np.clip(x + shift, 0, W - 1), 0]
    out[..., 2] = base[np.clip(y, 0, H - 1), np.clip(x - shift, 0, W - 1), 2]
    return out


def cinematic_punch(base, p, size):
    W, H = size
    q = cycle(p)
    zoom = 1.03 + 0.055 * math.sin(math.pi * q)
    im = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), 'RGB')
    cw, ch = int(W * zoom), int(H * zoom)
    big = im.resize((cw, ch), Image.Resampling.LANCZOS)
    canvas = Image.new('RGB', size, (6, 10, 18))
    canvas.paste(big, (int((W - cw) / 2), int((H - ch) / 2)))
    arr = np.asarray(canvas).astype(np.float32)
    flash = max(0, 1 - abs(p - 0.5) / 0.18)
    arr += flash * np.array([24, 30, 42])
    # Speed ghost: two shifted copies blended by pulse.
    ghost = np.asarray(canvas).astype(np.float32)
    ghost = np.roll(ghost, int(12 * flash), axis=1)
    arr = arr * (1 - 0.25 * flash) + ghost * (0.25 * flash)
    overlay = Image.new('RGBA', size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    rng = np.random.default_rng(77)
    for i in range(40):
        x = int(rng.uniform(0, W))
        y = int(rng.uniform(0, H))
        r = 1 + rng.random() * 2.5
        d.ellipse((x - r, y - r, x + r, y + r), fill=(190, 225, 255, int(90 * flash)))
    frame = Image.alpha_composite(Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), 'RGB').convert('RGBA'), overlay).convert('RGB')
    bloom = frame.filter(ImageFilter.GaussianBlur(radius=5))
    bloom = ImageChops.multiply(bloom, Image.new('RGB', size, (170, 170, 170)))
    frame = ImageChops.add(frame, bloom, scale=2.1)
    return np.asarray(frame).astype(np.float32)


def render_frame(base, variant, p, t, size):
    if variant.startswith('1-'):
        arr = blocks_assemble(base, p, size)
    elif variant.startswith('2-'):
        arr = radial_shatter(base, p, size)
    elif variant.startswith('3-'):
        return petal_particles(base, p, size)
    elif variant.startswith('4-'):
        arr = mirror_puzzle(base, p, size)
    elif variant.startswith('5-'):
        arr = fluid_waves(base, p, size)
    else:
        arr = cinematic_punch(base, p, size)
    arr = vignette(arr.copy(), size[0], size[1])
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), 'RGB')


def render_variant(name, desc, base, size):
    frame_dir = FRAMES / name
    if frame_dir.exists():
        shutil.rmtree(frame_dir)
    frame_dir.mkdir(parents=True)

    last_error = None
    for n in range(FRAMES_COUNT):
        t = n / FPS
        p = n / FRAMES_COUNT
        try:
            frame = render_frame(base, name, p, t, size)
            frame.save(frame_dir / f'frame_{n:04d}.png', compress_level=1)
        except Exception as exc:
            last_error = f'frame {n}: {exc}'
            raise
    if last_error:
        raise RuntimeError(last_error)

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
    (BUILD / 'render-result-six-variants.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
