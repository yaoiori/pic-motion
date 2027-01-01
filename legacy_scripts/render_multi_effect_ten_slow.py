from pathlib import Path
import subprocess, math, json, shutil, sys
from PIL import Image, ImageDraw
import numpy as np

SRC = Path(r'J:\壁纸大全\wallpaper effects')
OUT = SRC / 'animated-wallpaper-multi-effect-ten-slow-16s'
BUILD = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build')
FRAMES = BUILD / 'frames-multi-effect-ten-slow-16s'
QA = BUILD / 'qa-multi-effect-ten-slow-16s'
RESULT = BUILD / 'render-result-multi-effect-ten-slow-16s.json'
OUT.mkdir(parents=True, exist_ok=True)
FRAMES.mkdir(parents=True, exist_ok=True)
QA.mkdir(parents=True, exist_ok=True)

FPS = 30
DURATION = 16.0
FRAMES_COUNT = int(round(FPS * DURATION))
WIDTH, HEIGHT = 1280, 720
TARGET_BITRATE = '900k'
MAX_BITRATE = '1040k'
BUF_SIZE = '1100k'
VIDEO_BITRATE_LIMIT = 1_100_000
FORMAT_BITRATE_LIMIT = 1_100_000
SEGMENT = 3.2
FADE = 1.25
SLOW = 0.38
INTRO_HOLD = 0.9

VARIANTS = [
    ('1-block-fluid-petal-orbit-breeze', ['block', 'fluid', 'petal', 'orbit', 'breeze'], 1101),
    ('2-mirror-breeze-glow-petal-sweep', ['mirror', 'breeze', 'glow', 'petal', 'sweep'], 1202),
    ('3-fluid-sweep-orbit-wisp-petal', ['fluid', 'sweep', 'orbit', 'wisp', 'petal'], 1303),
    ('4-block-breeze-petal-glitch-glow', ['block', 'breeze', 'petal', 'glitch', 'glow'], 1404),
    ('5-mirror-fluid-sweep-glow-orbit', ['mirror', 'fluid', 'sweep', 'glow', 'orbit'], 1505),
    ('6-petal-orbit-breeze-block-wisp', ['petal', 'orbit', 'breeze', 'block', 'wisp'], 1606),
    ('7-fluid-mirror-wisp-petal-glow', ['fluid', 'mirror', 'wisp', 'petal', 'glow'], 1707),
    ('8-block-sweep-orbit-glow-breeze', ['block', 'sweep', 'orbit', 'glow', 'breeze'], 1808),
    ('9-breeze-glitch-fluid-petal-mirror', ['breeze', 'glitch', 'fluid', 'petal', 'mirror'], 1909),
    ('10-mirror-block-wisp-orbit-sweep', ['mirror', 'block', 'wisp', 'orbit', 'sweep'], 2010),
]

_GRID_CACHE = {}
_VIGNETTE_MASK_CACHE = {}
_BASE_IMAGE_CACHE = {"base": None, "image": None}
_PARTICLE_SPEC_CACHE = {}


def coordinate_grids(width, height):
    key = (int(width), int(height))
    grids = _GRID_CACHE.get(key)
    if grids is None:
        yy, xx = np.mgrid[0:height, 0:width]
        grids = (yy, xx, xx / width, yy / height)
        _GRID_CACHE[key] = grids
    return grids


def base_uint8_image(base):
    # 同一任务的 base 数组在所有帧中保持不变；各效果只读取或复制，不原地修改。
    cache = _BASE_IMAGE_CACHE
    if cache["base"] is not base:
        cache["base"] = base
        cache["image"] = Image.fromarray(
            np.clip(base, 0, 255).astype(np.uint8), 'RGB'
        )
    return cache["image"]


def vignette_mask(width, height, strength=0.55):
    key = (int(width), int(height), float(strength))
    mask = _VIGNETTE_MASK_CACHE.get(key)
    if mask is None:
        _yy, _xx, u, v = coordinate_grids(width, height)
        r = np.sqrt(((u - 0.5) * width / height) ** 2 + (v - 0.5) ** 2)
        mask = np.clip((r - 0.55) / 0.45, 0, 1)
        _VIGNETTE_MASK_CACHE[key] = mask
    return mask


def particle_specs(kind, seed, width, height):
    key = (kind, int(seed), int(width), int(height))
    specs = _PARTICLE_SPEC_CACHE.get(key)
    if specs is not None:
        return specs

    rng = np.random.default_rng(seed)
    colors = [(170, 225, 255), (255, 220, 245), (255, 242, 196), (220, 255, 240)]
    count = 56 if kind == 'petal' else 46 if kind == 'orbit' else 10
    specs = []
    for i in range(count):
        phase = rng.uniform(0, 2 * math.pi)
        speed = 0.040 + 0.022 * (i % 5)
        radius = min(width, height) * (0.20 + 0.32 * ((i * 13) % 10) / 10)
        alpha_factor = 0.55 + 0.45 * ((i * 17) % 10) / 10
        color = colors[i % len(colors)]
        petal = 5.0 + (i % 4) * 2.0
        trail = 26 + (i % 3) * 14
        specs.append((phase, speed, radius, alpha_factor, color, petal, trail))
    _PARTICLE_SPEC_CACHE[key] = specs
    return specs


def source_image():
    for p in SRC.iterdir():
        if p.is_file() and p.suffix.lower() in {'.png', '.jpg', '.jpeg', '.webp', '.bmp'}:
            if '微信图片_20241011190735' in p.name:
                return p
    raise FileNotFoundError('source image not found')


def clamp01(x):
    return max(0.0, min(1.0, x))


def smoothstep(x):
    x = clamp01(x)
    return x * x * (3 - 2 * x)


def segment_weight(t, index):
    center = index * SEGMENT + SEGMENT / 2
    d = abs(t - center)
    half = SEGMENT / 2
    if d >= half + FADE:
        return 0.0
    return smoothstep((half + FADE - d) / FADE)


def load_base():
    src = source_image()
    im = Image.open(src).convert('RGB').resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    return np.asarray(im).astype(np.float32), (WIDTH, HEIGHT), src


def vignette(arr, W, H, strength=0.55):
    dark = vignette_mask(W, H, strength)
    arr[..., 0] *= 1 - dark * 0.20 * strength
    arr[..., 1] *= 1 - dark * 0.20 * strength
    arr[..., 2] *= 1 - dark * 0.16 * strength
    return arr


def ambient_zoom(base, t, size):
    W, H = size
    zoom = 1.008 + 0.004 * math.sin(2 * math.pi * t / 6.5)
    dx = int(W * 0.004 * math.sin(2 * math.pi * t / 7.5))
    dy = int(H * 0.003 * math.cos(2 * math.pi * t / 6.2))
    im = base_uint8_image(base)
    cw, ch = int(W * zoom), int(H * zoom)
    big = im.resize((cw, ch), Image.Resampling.LANCZOS)
    canvas = Image.new('RGB', size, (10, 18, 30))
    canvas.paste(big, (int((W - cw) / 2 + dx), int((H - ch) / 2 + dy)))
    return np.asarray(canvas).astype(np.float32)


def ambient_wave(arr, t, size, amp=0.8):
    W, H = size
    yy, xx, u, v = coordinate_grids(W, H)
    wave = np.sin(11 * v - 2 * math.pi * t / 5.5 + 1.6 * np.sin(9 * u + 2 * math.pi * t / 6.2))
    dx = (wave * amp).astype(np.int32)
    dy = (np.sin(10 * u + 2 * math.pi * t / 5.8) * amp * 0.5).astype(np.int32)
    x = np.clip(xx + dx, 0, W - 1)
    y = np.clip(yy + dy, 0, H - 1)
    return arr[y, x]


def draw_particles(base_img, q, st, size, seed, kind):
    W, H = size
    overlay = Image.new('RGBA', size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    cx, cy = W * 0.52, H * 0.50
    specs = particle_specs(kind, seed, W, H)
    for i, (phase, speed, radius, alpha_factor, col, petal, trail) in enumerate(specs):
        ang = phase + 2 * math.pi * speed * st
        x = cx + math.cos(ang) * radius
        y = cy + math.sin(ang) * radius * 0.72
        alpha = int(40 + 90 * q * alpha_factor)
        if kind == 'petal':
            rot = ang + math.pi / 2
            p1 = (x + math.cos(rot) * petal, y + math.sin(rot) * petal)
            p2 = (x - math.cos(rot) * petal, y - math.sin(rot) * petal)
            d.line((p1[0], p1[1], p2[0], p2[1]), fill=(*col, alpha), width=3)
        elif kind == 'wisp':
            d.arc((x - trail, y - trail * 0.45, x + trail, y + trail * 0.45),
                  ang * 180 / math.pi, ang * 180 / math.pi + 90, fill=(*col, alpha), width=3)
        else:
            r = 1.8 + (i % 3) * 1.0
            d.ellipse((x - r, y - r, x + r, y + r), fill=(*col, alpha))
    return Image.alpha_composite(base_img.convert('RGBA'), overlay).convert('RGB')


def block_effect(base, q, st, size, seed, mode='arc'):
    W, H = size
    out = base.copy()
    cols, rows = 16, 9
    for yy in range(rows):
        for xx in range(cols):
            delay = ((xx * 11 + yy * 7) % 10) / 10
            enter = smoothstep((q - delay * 0.35) / 0.65)
            x0, x1 = int(xx * W / cols), int((xx + 1) * W / cols)
            y0, y1 = int(yy * H / rows), int((yy + 1) * H / rows)
            if mode == 'arc':
                ang = 2 * math.pi * st / 8.0 + xx * 0.25
                dx = int(q * math.cos(ang) * W * 0.010)
                dy = int(q * math.sin(ang) * H * 0.008)
            else:
                dx = int(q * ((xx % 2) * 2 - 1) * W * 0.009)
                dy = int(q * ((yy % 2) * 2 - 1) * H * 0.007)
            block = base[y0:y1, x0:x1]
            shifted = np.roll(np.roll(block, dx, axis=1), dy, axis=0)
            alpha = 0.16 + 0.20 * enter
            out[y0:y1, x0:x1] = out[y0:y1, x0:x1] * (1 - alpha) + shifted * alpha
    return out


def fluid_effect(base, q, st, size):
    W, H = size
    yy, xx, u, v = coordinate_grids(W, H)
    wave = np.sin(11 * v - 2 * math.pi * st / 5.8 + 1.8 * np.sin(9 * u + 2 * math.pi * st / 6.4))
    dx = (wave * 5.2 * q).astype(np.int32)
    dy = (np.sin(10 * u + 2 * math.pi * st / 5.6) * 3.2 * q).astype(np.int32)
    x = np.clip(xx + dx, 0, W - 1)
    y = np.clip(yy + dy, 0, H - 1)
    out = base[y, x]
    shift = int(2.5 * q * math.sin(2 * math.pi * st / 6.0))
    if shift:
        out[..., 0] = base[np.clip(y, 0, H - 1), np.clip(x + shift, 0, W - 1), 0]
        out[..., 2] = base[np.clip(y, 0, H - 1), np.clip(x - shift, 0, W - 1), 2]
    return out


def mirror_effect(base, q, st, size, seed):
    W, H = size
    base_im = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), 'RGB')
    out = Image.new('RGB', size, (10, 16, 28))
    tiles_x, tiles_y = 5, 3
    drift = int(W * 0.006 * math.sin(2 * math.pi * st / 7.2))
    for yy in range(tiles_y):
        for xx in range(tiles_x):
            x0, x1 = int(xx * W / tiles_x), int((xx + 1) * W / tiles_x)
            y0, y1 = int(yy * H / tiles_y), int((yy + 1) * H / tiles_y)
            tile = base_im.crop((x0, y0, x1, y1))
            if xx >= tiles_x // 2:
                flipped = tile.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                tile = Image.blend(tile, flipped, q * 0.22)
            gap = (1 - q) * W * 0.012
            tx = int(x0 + (xx % 2 * 2 - 1) * gap + drift * 0.3)
            ty = int(y0 + (yy % 2 * 2 - 1) * gap * 0.5)
            out.paste(tile, (tx, ty))
    return np.asarray(out).astype(np.float32)


def glitch_effect(base, q, st, size, seed):
    W, H = size
    out = base.copy()
    slices = 9
    for i in range(slices):
        y0 = int(i * H / slices)
        y1 = int((i + 1) * H / slices)
        shift = int(W * 0.024 * q * math.sin(i * 1.3 + st * 2.1))
        if shift:
            out[y0:y1] = np.roll(out[y0:y1], shift, axis=1)
    shift = int(2.5 * q * math.sin(2 * math.pi * st / 5.0))
    if shift:
        out[..., 0] = np.roll(out[..., 0], shift, axis=1)
        out[..., 2] = np.roll(out[..., 2], -shift, axis=1)
    return out


def punch_effect(base, q, st, size, seed):
    W, H = size
    zoom = 1.015 + 0.018 * math.sin(math.pi * q)
    im = base_uint8_image(base)
    cw, ch = int(W * zoom), int(H * zoom)
    big = im.resize((cw, ch), Image.Resampling.LANCZOS)
    canvas = Image.new('RGB', size, (6, 10, 18))
    canvas.paste(big, (int((W - cw) / 2), int((H - ch) / 2)))
    arr = np.asarray(canvas).astype(np.float32)
    flash = max(0, 1 - abs(q - 0.5) / 0.30)
    arr += flash * np.array([14, 18, 26])
    ghost = np.roll(arr, int(8 * flash), axis=1)
    arr = arr * (1 - 0.16 * flash) + ghost * 0.16 * flash
    overlay = Image.new('RGBA', size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    rng = np.random.default_rng(seed)
    for _ in range(22):
        x = int(rng.uniform(0, W))
        y = int(rng.uniform(0, H))
        r = 1 + rng.random() * 1.8
        d.ellipse((x - r, y - r, x + r, y + r), fill=(190, 225, 255, int(60 * flash)))
    frame = Image.alpha_composite(Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), 'RGB').convert('RGBA'), overlay).convert('RGB')
    return np.asarray(frame).astype(np.float32)


def breeze_effect(base, q, st, size):
    W, H = size
    yy, xx, u, v = coordinate_grids(W, H)
    dx = (np.sin(8 * v + 2 * math.pi * st / 6.5) * 1.8 * q).astype(np.int32)
    dy = (np.cos(9 * u + 2 * math.pi * st / 5.8) * 1.1 * q).astype(np.int32)
    x = np.clip(xx + dx, 0, W - 1)
    y = np.clip(yy + dy, 0, H - 1)
    return base[y, x]


def sweep_effect(base, q, st, size):
    W, H = size
    arr = base.copy()
    band = (st / (DURATION * SLOW)) * 1.8 - 0.4
    _yy, _xx, u, v = coordinate_grids(W, H)
    diag = u + v * 0.55
    dist = np.abs(diag - band)
    mask = np.clip(1 - dist / 0.22, 0, 1) * q
    arr[..., 0] += 36 * mask
    arr[..., 1] += 38 * mask
    arr[..., 2] += 46 * mask
    return arr


def glow_effect(base, q, st, size):
    W, H = size
    _yy, _xx, u, v = coordinate_grids(W, H)
    r = np.sqrt(((u - 0.52) * W / H) ** 2 + ((v - 0.50) * H / H) ** 2)
    halo = np.clip(1 - r / 0.55, 0, 1)
    breathe = 0.65 + 0.35 * math.sin(2 * math.pi * st / 6.0)
    arr = base.copy()
    arr[..., 0] += 22 * halo * q * breathe
    arr[..., 1] += 26 * halo * q * breathe
    arr[..., 2] += 34 * halo * q * breathe
    return arr


def render_effect(base, effect, q, st, size, seed):
    if effect == 'block':
        return block_effect(base, q, st, size, seed, 'arc' if seed % 2 else 'grid')
    if effect == 'fluid':
        return fluid_effect(base, q, st, size)
    if effect == 'mirror':
        return mirror_effect(base, q, st, size, seed)
    if effect == 'glitch':
        return glitch_effect(base, q, st, size, seed)
    if effect == 'punch':
        return punch_effect(base, q, st, size, seed)
    if effect == 'breeze':
        return breeze_effect(base, q, st, size)
    if effect == 'sweep':
        return sweep_effect(base, q, st, size)
    if effect == 'glow':
        return glow_effect(base, q, st, size)
    return base.copy()


def render_frame(base, schedule, seed, t, size):
    arr = ambient_zoom(base, t, size)
    arr = ambient_wave(arr, t, size, amp=0.8)
    envelope = smoothstep(t / INTRO_HOLD) * smoothstep((DURATION - t) / 1.0)

    active = []
    for i, effect in enumerate(schedule):
        w = segment_weight(t, i) * envelope
        if w > 0.02:
            active.append((w, effect, i))
    active.sort(reverse=True, key=lambda x: x[0])
    selected = active[:3]
    sumw = sum(w for w, _, _ in selected)
    scale = 1.0 / sumw if sumw > 1.0 else 1.0

    for w, effect, i in selected:
        q = smoothstep(w)
        eff = render_effect(base, effect, q, t * SLOW, size, seed + i)
        blend = w * scale
        arr = arr * (1 - blend) + eff * blend

    arr = vignette(arr.copy(), size[0], size[1], strength=0.55)
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), 'RGB')

    for particle in ('petal', 'orbit', 'wisp'):
        if particle in schedule:
            i = schedule.index(particle)
            pw = segment_weight(t, i) * envelope
            if pw > 0.02:
                img = draw_particles(img, smoothstep(pw), t * SLOW, size, seed + i, particle)
    img = draw_particles(img, 0.10, t * SLOW, size, seed, 'orbit')
    return img


def probe(path):
    res = subprocess.run([
        'ffprobe', '-v', 'error', '-show_entries',
        'format=duration,size,bit_rate:stream=index,codec_type,codec_name,codec_tag_string,width,height,nb_frames,avg_frame_rate,channels,sample_rate,bit_rate',
        '-of', 'json', str(path)
    ], capture_output=True, text=True, check=True)
    return json.loads(res.stdout)


def extract_frame(video: Path, frame_index: int, out: Path):
    subprocess.run([
        'ffmpeg', '-y', '-v', 'error', '-i', str(video),
        '-vf', f'select=eq(n\\,{frame_index})', '-frames:v', '1', str(out)
    ], check=True)


def render_variant(name, schedule, seed, base, size):
    frame_dir = FRAMES / name
    if frame_dir.exists():
        shutil.rmtree(frame_dir)
    frame_dir.mkdir(parents=True)

    for n in range(FRAMES_COUNT):
        t = n / FPS
        frame = render_frame(base, schedule, seed, t, size)
        frame.save(frame_dir / f'frame_{n:04d}.png', compress_level=1)

    mp4 = OUT / f'character__{name}__16s-720p-900k-hevc.mp4'
    cmd = [
        'ffmpeg', '-y', '-framerate', str(FPS), '-i', str(frame_dir / 'frame_%04d.png'),
        '-f', 'lavfi', '-i', 'anullsrc=channel_layout=stereo:sample_rate=48000',
        '-map', '0:v:0', '-map', '1:a?',
        '-c:v', 'hevc_nvenc', '-preset', 'p7', '-tune', 'hq', '-rc', 'vbr',
        '-b:v', TARGET_BITRATE, '-maxrate', MAX_BITRATE, '-bufsize', BUF_SIZE,
        '-rc-lookahead', '32', '-spatial-aq', '1', '-pix_fmt', 'yuv420p',
        '-b_ref_mode', 'middle', '-multipass', 'fullres', '-tag:v', 'hvc1',
        '-c:a', 'aac', '-b:a', '32k', '-shortest', str(mp4)
    ]
    subprocess.run(cmd, check=True)
    shutil.rmtree(frame_dir, ignore_errors=True)

    if not mp4.exists() or mp4.stat().st_size < 10240:
        raise RuntimeError(f'output missing or too small: {mp4}')

    meta = probe(mp4)
    video = next(s for s in meta['streams'] if s['codec_type'] == 'video')
    audio = [s for s in meta['streams'] if s['codec_type'] == 'audio']
    if video['codec_name'] != 'hevc' or video.get('codec_tag_string') != 'hvc1':
        raise RuntimeError('output is not HEVC/hvc1')
    if int(video['nb_frames']) != FRAMES_COUNT:
        raise RuntimeError(f"frame count mismatch: {video['nb_frames']} != {FRAMES_COUNT}")
    if int(video['width']) != size[0] or int(video['height']) != size[1]:
        raise RuntimeError('resolution changed')
    if len(audio) != 1:
        raise RuntimeError('audio track missing')
    if int(video['bit_rate']) > VIDEO_BITRATE_LIMIT:
        raise RuntimeError(f"video bitrate over 1100k: {video['bit_rate']}")
    if int(meta['format']['bit_rate']) > FORMAT_BITRATE_LIMIT:
        raise RuntimeError(f"format bitrate over 1100k: {meta['format']['bit_rate']}")

    subprocess.run(['ffmpeg', '-v', 'error', '-i', str(mp4), '-f', 'null', '-'], check=True)

    qa_dir = QA / name
    qa_dir.mkdir(parents=True, exist_ok=True)
    qa_indices = [0, 48, 96, 144, 192, 240, 288, 336, 372, 435, 479]
    labels = ['0s', '1.6s', '3.2s', '4.8s', '6.4s', '8s', '9.6s', '11.2s', '12.4s', '14.5s', '15.97s']
    thumbs = []
    for idx in qa_indices:
        frame_path = qa_dir / f'frame-{idx:03d}.png'
        extract_frame(mp4, idx, frame_path)
        thumbs.append(Image.open(frame_path).resize((180, 101), Image.Resampling.LANCZOS))

    last_prev = qa_dir / 'frame-465.png'
    last_last = qa_dir / 'frame-479.png'
    extract_frame(mp4, 465, last_prev)
    diff_prev = np.asarray(Image.open(last_prev).convert('RGB')).astype(np.float32)
    diff_last = np.asarray(Image.open(last_last).convert('RGB')).astype(np.float32)
    motion_mae = float(np.abs(diff_last - diff_prev).mean())

    sheet = Image.new('RGB', (180 * len(thumbs), 126), 'white')
    draw = ImageDraw.Draw(sheet)
    for i, thumb in enumerate(thumbs):
        sheet.paste(thumb, (i * 180, 25))
        draw.text((i * 180 + 5, 5), f'{name[:18]} {labels[i]}', fill='black')
    contact = qa_dir / 'contact.jpg'
    sheet.save(contact, quality=92)

    return {
        'file': mp4.name,
        'schedule': schedule,
        'meta': meta,
        'size_mb': round(mp4.stat().st_size / 1024 / 1024, 2),
        'last_0_5s_motion_mae': round(motion_mae, 3),
        'contact': str(contact)
    }


def preview_contacts(base, size):
    sheet = Image.new('RGB', (180 * 6, 126 * len(VARIANTS)), 'white')
    draw = ImageDraw.Draw(sheet)
    for row, (name, schedule, seed) in enumerate(VARIANTS):
        for col, idx in enumerate([48, 120, 144, 240, 336, 432]):
            frame = render_frame(base, schedule, seed, idx / FPS, size)
            thumb = frame.resize((180, 101), Image.Resampling.LANCZOS)
            sheet.paste(thumb, (col * 180, row * 126 + 25))
            draw.text((col * 180 + 5, row * 126 + 5), f'{name[:16]} {col+1}', fill='black')
    out = QA / 'preview-contact.jpg'
    sheet.save(out, quality=92)
    print(out)


def main():
    base, size, src = load_base()
    if '--preview' in sys.argv:
        preview_contacts(base, size)
        return
    results = []
    for name, schedule, seed in VARIANTS:
        results.append(render_variant(name, schedule, seed, base, size))
    RESULT.write_text(
        json.dumps({'source': str(src), 'size': list(size), 'results': results}, ensure_ascii=False, indent=2),
        encoding='utf-8')
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
