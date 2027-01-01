import importlib.util, subprocess, json, shutil, math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter
import numpy as np

BUILD = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build')
spec = importlib.util.spec_from_file_location('ten', BUILD / 'render_multi_effect_ten_slow.py')
ten = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ten)

SRC = ten.SRC
OUT = SRC / 'animated-wallpaper-rim-smooth-three'
FRAMES = BUILD / 'frames-rim-smooth-three'
QA = BUILD / 'qa-rim-smooth-three'
OUT.mkdir(parents=True, exist_ok=True)
FRAMES.mkdir(parents=True, exist_ok=True)
QA.mkdir(parents=True, exist_ok=True)

FPS = 30
W, H = ten.WIDTH, ten.HEIGHT
T = 8.0
FRAMES_COUNT = int(round(FPS * T))
TARGET_BITRATE = ten.TARGET_BITRATE
MAX_BITRATE = ten.MAX_BITRATE
BUF_SIZE = ten.BUF_SIZE
VIDEO_LIMIT = ten.VIDEO_BITRATE_LIMIT
FORMAT_LIMIT = ten.FORMAT_BITRATE_LIMIT

base, size, src = ten.load_base()

yy_g, xx_g = np.mgrid[0:H, 0:W]
uu, vv = xx_g / W, yy_g / H

_dx = (uu - 0.56) / 0.52
_dy = (vv - 0.52) / 0.62
_dist = np.sqrt(_dx * _dx + _dy * _dy)
_mask = np.clip((1.05 - _dist) / 0.35, 0, 1)
MASK = np.asarray(Image.fromarray((_mask * 255).astype(np.uint8), 'L')
                  .filter(ImageFilter.GaussianBlur(radius=18)), dtype=np.float32) / 255.0
_MASK_BLUR = np.asarray(Image.fromarray((_mask * 255).astype(np.uint8), 'L')
                        .filter(ImageFilter.GaussianBlur(radius=12)), dtype=np.float32) / 255.0
RIM = np.clip(MASK - _MASK_BLUR, 0, 1)

TAIL_LEN = 2.8          # 末段缓慢消散时长（秒）
MID_IN = 3.4            # 第二半新动效开始淡入
MID_LEN = 1.5           # 新动效淡入时长


def clamp01(x):
    return max(0.0, min(1.0, x))


def smoothstep(x):
    x = clamp01(x)
    return x * x * (3 - 2 * x)


def env(t):
    """整体幅度：1.3s 缓起，末段 2.8s 缓慢消散，不瞬间回到原图。"""
    rise = smoothstep(t / 1.3)
    tail = 1 - smoothstep((t - (T - TAIL_LEN)) / TAIL_LEN)
    return rise * tail


def mid_weight(t):
    """第二半新动效：3.4s 起简单淡入，随尾段一起缓慢消散。"""
    return smoothstep((t - MID_IN) / MID_LEN) * env(t)


# ---------- 周期暖雾 ----------
def fog_veil(arr, q, st, seed=0):
    cycle = 0.5 + 0.5 * math.sin(2 * math.pi * st * 2.0 + seed)
    thick = 0.55 + 0.45 * cycle
    cx = 0.5 + 0.08 * math.sin(2 * math.pi * st / 7 + seed)
    cy = 0.5 + 0.05 * math.cos(2 * math.pi * st / 8 + seed)
    r = np.sqrt(((uu - cx) / 0.62) ** 2 + ((vv - cy) / 0.72) ** 2)
    halo = np.clip(1 - r, 0, 1)
    veil = 0.10 + 0.10 * cycle
    out = arr.copy()
    out[..., 0] += 24 * halo * q * thick + 10 * veil * q
    out[..., 1] += 18 * halo * q * thick + 8 * veil * q
    out[..., 2] += 12 * halo * q * thick + 5 * veil * q
    return np.clip(out, 0, 255)


# ---------- 柔和对角扫光（一次，慢速掠过） ----------
def sheen_sweep(arr, tau, q, bright=0.72):
    coord = uu - 0.40 * vv
    center = -0.35 + 1.70 * tau
    d = np.abs(coord - center)
    core = np.exp(-((d / 0.05) ** 2))
    halo = np.exp(-((d / 0.18) ** 2))
    light = (core[..., None] * np.array([64, 68, 80], np.float32)
             + halo[..., None] * np.array([20, 22, 28], np.float32)) * bright
    return np.clip(arr + light * q, 0, 255)


def ribbon_rows(arr, q, st, amp=0.020):
    out = arr.copy()
    rows = 12
    for yy in range(rows):
        y0, y1 = int(yy * H / rows), int((yy + 1) * H / rows)
        wave = math.sin(yy * 0.9 + 2 * math.pi * st / 6)
        dx = int(q * W * amp * wave)
        shifted = np.roll(arr[y0:y1], dx, axis=1)
        out[y0:y1] = out[y0:y1] * (1 - 0.22 * q) + shifted * (0.22 * q)
    return out


def rim_highlight(img, q, size):
    tint = Image.new('RGBA', size, (220, 240, 255, 0))
    tint.putalpha(Image.fromarray((RIM * 120 * q).astype(np.uint8), 'L'))
    out = Image.alpha_composite(img.convert('RGBA'), tint)
    glow = Image.fromarray((MASK * 78 * q).astype(np.uint8), 'L').filter(ImageFilter.GaussianBlur(radius=10))
    glow_layer = Image.new('RGBA', size, (200, 225, 255, 0))
    glow_layer.putalpha(glow)
    return Image.alpha_composite(out, glow_layer).convert('RGB')


def frost_flakes(img, q, st, size, seed, count):
    overlay = Image.new('RGBA', size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    rng = np.random.default_rng(seed)
    for i in range(count):
        x = rng.uniform(0.08, 0.92) * W
        y = rng.uniform(0.12, 0.88) * H
        y += 12 * math.sin(2 * math.pi * st / 6 + i)
        r = 5 + rng.random() * 9
        alpha = int(50 + 28 * q * rng.random())
        col = (215, 235, 250, alpha)
        d.ellipse((x - r, y - r * 0.7, x + r, y + r * 0.7), fill=col)
    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=1.5))
    return Image.alpha_composite(img.convert('RGBA'), overlay).convert('RGB')


def translucent_bokeh(img, q, st, size, seed, count, big=False):
    overlay = Image.new('RGBA', size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    rng = np.random.default_rng(seed)
    cx, cy = W * 0.5, H * 0.52
    colors = [(205, 230, 255), (255, 225, 245), (255, 244, 214)]
    for i in range(count):
        ang = rng.uniform(0, 2 * math.pi)
        radius = min(W, H) * (0.20 + 0.30 * rng.random())
        x = cx + math.cos(ang + 2 * math.pi * st / 9.0) * radius
        y = cy + math.sin(ang + 2 * math.pi * st / 9.0) * radius * 0.72
        r = (7.0 + rng.random() * 9.0) if big else (2.0 + rng.random() * 3.6)
        alpha = int((28 + 50 * q) * rng.random())
        d.ellipse((x - r, y - r, x + r, y + r), fill=(*colors[i % 3], alpha))
    return Image.alpha_composite(img.convert('RGBA'), overlay).convert('RGB')


def flow_ribbon(img, q, st, seed, color, alpha=110, width=6, phase=0.0):
    overlay = Image.new('RGBA', size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    pts = []
    for i in range(21):
        x = W * i / 20
        y = H * 0.55 + H * 0.16 * math.sin(2 * math.pi * (i / 20) * 1.5 + phase + 2 * math.pi * st / 7) \
            + H * 0.05 * math.cos(2 * math.pi * st / 5 + phase)
        pts.append((x, y))
    d.line(pts, fill=(*color, int(alpha * q)), width=width, joint='curve')
    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=1))
    return Image.alpha_composite(img.convert('RGBA'), overlay).convert('RGB')


def rising_motes(img, q, st, size, seed, count=28):
    """第二半：暖白光粒缓缓上浮，越靠上越淡。"""
    overlay = Image.new('RGBA', size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    rng = np.random.default_rng(seed)
    for i in range(count):
        phase = rng.random()
        x = rng.uniform(0.1, 0.9) * W
        rise = (st * 0.45 + phase) % 1.0
        y = H * (1.02 - 0.78 * rise)
        r = 2.2 + rng.random() * 4.0
        a = int(125 * q * (1 - rise) * rng.random())
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 226, 188, a))
    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=1.2))
    return Image.alpha_composite(img.convert('RGBA'), overlay).convert('RGB')


# ---------- 变体 ----------
class Variant:
    def __init__(self, tag, seed, mode):
        self.tag = tag
        self.seed = seed
        self.mode = mode   # mote / ribbon / bokeh

    def render(self, t):
        e = env(t)
        m = mid_weight(t)
        st = t / T
        arr = base.copy()
        # 微风保留低幅残量，尾段不瞬间回到原图
        breeze_q = 0.10 + 0.14 * e
        arr = ten.breeze_effect(arr, breeze_q, st, size)
        arr = ribbon_rows(arr, 0.22 * e, st)
        arr = fog_veil(arr, e, st, self.seed)
        tau = clamp01(t / (T * 0.75))
        arr = sheen_sweep(arr, tau, e)
        arr = ten.vignette(arr.copy(), W, H, strength=0.55)
        img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), 'RGB')

        img = rim_highlight(img, 0.9 * e, size)
        img = frost_flakes(img, 0.85 * e, st, size, self.seed, 28)
        img = translucent_bokeh(img, 0.55 * e, st, size, self.seed, 18, big=False)

        # 第二半新动效
        if self.mode == 'mote':
            img = rising_motes(img, m, st, size, self.seed + 11, count=24)
        elif self.mode == 'ribbon':
            img = flow_ribbon(img, m, st, self.seed + 12, (255, 214, 170),
                              alpha=110, width=6, phase=0.6)
        elif self.mode == 'bokeh':
            img = translucent_bokeh(img, m, st, size, self.seed + 13, 14, big=True)
        return img


VARIANTS = [
    Variant('01-rim-flake-mote-rise', 7201, 'mote'),
    Variant('02-rim-flake-warm-ribbon', 7202, 'ribbon'),
    Variant('03-rim-flake-bokeh-rise', 7203, 'bokeh'),
]


def render_mp4(v: Variant):
    frame_dir = FRAMES / v.tag
    if frame_dir.exists():
        shutil.rmtree(frame_dir)
    frame_dir.mkdir(parents=True)

    for n in range(FRAMES_COUNT):
        frame = v.render(n / FPS)
        frame.save(frame_dir / f'frame_{n:04d}.png', compress_level=1)

    mp4 = OUT / f'character__{v.tag}__8s-720p-900k-hevc.mp4'
    cmd = [
        'ffmpeg', '-y', '-framerate', str(FPS), '-i', str(frame_dir / 'frame_%04d.png'),
        '-f', 'lavfi', '-i', 'anullsrc=channel_layout=stereo:sample_rate=48000',
        '-map', '0:v:0', '-map', '1:a?',
        '-c:v', 'hevc_nvenc', '-preset', 'p7', '-tune', 'hq', '-rc', 'cbr',
        '-b:v', TARGET_BITRATE, '-maxrate', MAX_BITRATE, '-bufsize', BUF_SIZE,
        '-cbr_padding', '1',
        '-rc-lookahead', '32', '-spatial-aq', '1', '-pix_fmt', 'yuv420p',
        '-b_ref_mode', 'middle', '-multipass', 'fullres', '-tag:v', 'hvc1',
        '-c:a', 'aac', '-b:a', '32k', '-shortest', str(mp4)
    ]
    subprocess.run(cmd, check=True)
    shutil.rmtree(frame_dir, ignore_errors=True)

    if not mp4.exists() or mp4.stat().st_size < 10240:
        raise RuntimeError(f'output missing: {mp4}')

    meta = ten.probe(mp4)
    video = next(s for s in meta['streams'] if s['codec_type'] == 'video')
    audio = [s for s in meta['streams'] if s['codec_type'] == 'audio']
    if video['codec_name'] != 'hevc' or video.get('codec_tag_string') != 'hvc1':
        raise RuntimeError(f'{v.tag}: not HEVC/hvc1')
    if int(video['nb_frames']) != FRAMES_COUNT:
        raise RuntimeError(f"{v.tag}: frames {video['nb_frames']} != {FRAMES_COUNT}")
    if int(video['width']) != W or int(video['height']) != H:
        raise RuntimeError(f'{v.tag}: resolution changed')
    if len(audio) != 1:
        raise RuntimeError(f'{v.tag}: audio missing')
    if int(video['bit_rate']) > VIDEO_LIMIT:
        raise RuntimeError(f'{v.tag}: video bitrate over limit')
    if int(meta['format']['bit_rate']) > FORMAT_LIMIT:
        raise RuntimeError(f'{v.tag}: format bitrate over limit')
    subprocess.run(['ffmpeg', '-v', 'error', '-i', str(mp4), '-f', 'null', '-'], check=True)

    qa_dir = QA / v.tag
    qa_dir.mkdir(parents=True, exist_ok=True)
    frac = [0.08, 0.30, 0.46, 0.66, 0.92]
    thumbs = []
    for f in frac:
        idx = min(FRAMES_COUNT - 1, int(round(f * FRAMES_COUNT)))
        fp = qa_dir / f'frame-{idx:03d}.png'
        ten.extract_frame(mp4, idx, fp)
        thumbs.append(Image.open(fp).resize((180, 101), Image.Resampling.LANCZOS))
    sheet = Image.new('RGB', (180 * len(thumbs), 126), 'white')
    d = ImageDraw.Draw(sheet)
    for i, thumb in enumerate(thumbs):
        sheet.paste(thumb, (i * 180, 25))
        d.text((i * 180 + 5, 5), f'{v.tag[:22]} {i+1}', fill='black')
    contact = qa_dir / 'contact.jpg'
    sheet.save(contact, quality=92)

    return {
        'file': mp4.name,
        'tag': v.tag,
        'duration_s': T,
        'frames': FRAMES_COUNT,
        'video_kbps': round(int(video['bit_rate']) / 1000, 1),
        'format_kbps': round(int(meta['format']['bit_rate']) / 1000, 1),
        'size_mb': round(mp4.stat().st_size / 1024 / 1024, 2),
        'contact': str(contact)
    }


def main():
    results = []
    for v in VARIANTS:
        print(f'== render {v.tag} ==', flush=True)
        results.append(render_mp4(v))
    (BUILD / 'render-result-rim-smooth-three.json').write_text(
        json.dumps({'source': str(src), 'size': list(size), 'results': results},
                   ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
