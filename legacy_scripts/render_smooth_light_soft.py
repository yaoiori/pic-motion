import importlib.util
import json
import math
import shutil
import subprocess
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

BUILD = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build\parallax-smooth-light-three')
SRC_IMAGE = Path(r'J:\壁纸大全\wallpaper effects\微信图片_20241011190735_clear.png')
OUT = Path(r'J:\壁纸大全\wallpaper effects\animated-parallax-six-smooth-light-three')
FRAMES = BUILD / 'frames'
QA = BUILD / 'qa'
RESULT = BUILD / 'render-result-parallax-smooth-light.json'

FPS = 30
W, H = 1280, 720
T = 6.0
SLOW_PERIOD = 6.0
LIGHT_PERIOD = 6.0
FRAMES_COUNT = int(round(FPS * T))
TARGET_BITRATE = '930k'
MAX_BITRATE = '1060k'
BUF_SIZE = '1100k'
LIMIT_BPS = 1_100_000

yy_g, xx_g = np.mgrid[0:H, 0:W]
UU, VV = xx_g / W, yy_g / H
CENTER_MASK = np.clip(1.0 - np.sqrt(((UU - 0.50) / 0.34) ** 2 + ((VV - 0.50) / 0.42) ** 2), 0, 1)
OUTSIDE_MASK = 1.0 - CENTER_MASK * 0.82


def clamp01(x):
    return max(0.0, min(1.0, float(x)))


def smoothstep(x):
    x = clamp01(x)
    return x * x * (3 - 2 * x)


def load_base():
    data = np.fromfile(str(SRC_IMAGE), dtype=np.uint8)
    im = Image.open(BytesIO(data)).convert('RGB').resize((W, H), Image.Resampling.LANCZOS)
    return np.asarray(im).astype(np.float32), im


BASE, BASE_IMG = load_base()


def build_layers(im):
    rgba = im.convert('RGBA')
    dx = (UU - 0.50) / 0.52
    dy = (VV - 0.50) / 0.62
    dist = np.sqrt(dx * dx + dy * dy)
    mask = np.clip((1.05 - dist) / 0.35, 0, 1)
    mask = np.asarray(Image.fromarray((mask * 255).astype(np.uint8), 'L')
                      .filter(ImageFilter.GaussianBlur(radius=18)), dtype=np.float32) / 255.0
    front = rgba.copy()
    front.putalpha(Image.fromarray((mask * 255).astype(np.uint8), 'L'))
    back = rgba.copy()
    back_layer = Image.alpha_composite(
        Image.new('RGBA', (W, H), (120, 145, 170, 255)), back)
    back_layer = back_layer.filter(ImageFilter.GaussianBlur(radius=4))
    return [front, rgba.copy(), back_layer]


LAYERS = build_layers(BASE_IMG)


def shift_layer(layer, zoom, dx, dy, blur=0):
    cw, ch = int(W * zoom), int(H * zoom)
    big = layer.resize((cw, ch), Image.Resampling.LANCZOS)
    if blur:
        big = big.filter(ImageFilter.GaussianBlur(radius=blur))
    # 子像素平移：用仿射变换保留小数位移，避免整数粘贴造成 1px 跳动
    ox = (W - cw) / 2 + dx
    oy = (H - ch) / 2 + dy
    canvas = big.transform(
        (W, H), Image.Transform.AFFINE,
        (1, 0, -ox, 0, 1, -oy),
        resample=Image.Resampling.BICUBIC
    )
    return canvas


def warm_band(arr, q, st, warm_mix):
    phase = 2 * math.pi * st * T / LIGHT_PERIOD
    pos = 0.50 + 0.14 * math.sin(phase)
    width = 2.30 + 0.35 * math.sin(phase + 1.2)
    warm = np.clip(1 - np.abs(UU - pos) * width, 0, 1) * q * warm_mix
    out = arr.copy()
    out[..., 0] += 18 * warm
    out[..., 1] += 9 * warm
    out[..., 2] += 3 * warm
    return np.clip(out, 0, 255)


def cool_sweep(arr, st, q, warm_mix):
    phase = 2 * math.pi * st * T / LIGHT_PERIOD
    coord = UU - 0.40 * VV
    center = 0.50 + 0.10 * math.sin(phase + math.pi / 2)
    core_w = 0.080 + 0.014 * math.sin(phase + 0.7)
    halo_w = 0.255 + 0.035 * math.sin(phase + 0.7)
    d = np.abs(coord - center)
    core = np.exp(-((d / core_w) ** 2))
    halo = np.exp(-((d / halo_w) ** 2))
    cool_mix = 1.0 - warm_mix
    light = core[..., None] * np.array([42, 50, 66], np.float32) * cool_mix
    light = light + halo[..., None] * np.array([13, 17, 25], np.float32) * cool_mix
    return np.clip(arr + light * q, 0, 255)


def soft_fog(arr, q, tint='mix'):
    r = np.sqrt(((UU - 0.5) * W / H) ** 2 + (VV - 0.5) ** 2)
    halo = np.clip(1 - r / 0.62, 0, 1) * q
    out = arr.copy()
    if tint == 'warm':
        out[..., 0] += 13 * halo
        out[..., 1] += 9 * halo
        out[..., 2] += 5 * halo
    elif tint == 'cool':
        out[..., 0] += 10 * halo
        out[..., 1] += 12 * halo
        out[..., 2] += 16 * halo
    else:
        out[..., 0] += 11 * halo
        out[..., 1] += 11 * halo
        out[..., 2] += 14 * halo
    return np.clip(out, 0, 255)


def translucent_veil(arr, q):
    veil = np.array([208, 222, 240], dtype=np.float32)
    a = q * (0.28 + 0.72 * OUTSIDE_MASK[..., None])
    return arr * (1 - a) + veil * a


def draw_bokeh(img, q, st, seed, count, big=False):
    overlay = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    rng = np.random.default_rng(seed)
    cx, cy = W * 0.50, H * 0.50
    colors = [(255, 220, 160), (255, 240, 210), (180, 220, 255), (220, 235, 255)]
    for i in range(count):
        ang = rng.uniform(0, 2 * math.pi)
        radius = min(W, H) * (0.18 + 0.22 * rng.random())
        orbit = 2 * math.pi * st * T / SLOW_PERIOD
        x = cx + math.cos(ang + orbit) * radius
        y = cy + math.sin(ang + orbit) * radius * 0.70
        r = (5.0 + rng.random() * 7.0) if big else (2.0 + rng.random() * 3.0)
        alpha = int((12 + 30 * q) * rng.random())
        col = colors[i % len(colors)]
        d.ellipse((x - r, y - r, x + r, y + r), fill=(*col, alpha))
    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=1.2 if big else 0.6))
    return Image.alpha_composite(img.convert('RGBA'), overlay).convert('RGB')


def draw_orbit(img, q, st, seed, count, streak=False):
    overlay = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    rng = np.random.default_rng(seed)
    cx, cy = W * 0.50, H * 0.50
    colors = [(170, 225, 255), (255, 220, 245), (255, 242, 196), (220, 255, 240)]
    for i in range(count):
        phase = rng.uniform(0, 2 * math.pi)
        speed = 0.016 + 0.009 * (i % 5)
        radius = min(W, H) * (0.18 + 0.22 * ((i * 13) % 10) / 10)
        ang = phase + 2 * math.pi * speed * st * T / SLOW_PERIOD
        x = cx + math.cos(ang) * radius
        y = cy + math.sin(ang) * radius * 0.70
        mx = (x / W - 0.50) / 0.34
        my = (y / H - 0.50) / 0.42
        center_keep = 1.0 - clamp01(1.0 - math.sqrt(mx * mx + my * my))
        alpha = int((28 + 58 * q) * center_keep * (0.55 + 0.45 * ((i * 17) % 10) / 10))
        col = colors[i % len(colors)]
        r = 1.6 + (i % 3) * 0.9
        d.ellipse((x - r, y - r, x + r, y + r), fill=(*col, alpha))
        if streak:
            sx = 10 * math.cos(ang)
            sy = 6 * math.sin(ang)
            d.line((x, y, x + sx, y + sy), fill=(*col, alpha), width=max(1, int(r / 2)))
    return Image.alpha_composite(img.convert('RGBA'), overlay).convert('RGB')


def vignette(arr, strength=0.42):
    dark = np.clip((np.sqrt(((UU - 0.5) * W / H) ** 2 + (VV - 0.5) ** 2) - 0.55) / 0.45, 0, 1)
    arr[..., 0] *= 1 - dark * 0.18 * strength
    arr[..., 1] *= 1 - dark * 0.18 * strength
    arr[..., 2] *= 1 - dark * 0.15 * strength
    return arr


class Variant:
    def __init__(self, tag, seed, drift, zoom, warm, sweep, fog, veil, bokeh_n, bokeh_big, particle_n, streak):
        self.tag = tag
        self.seed = seed
        self.drift = drift
        self.zoom = zoom
        self.warm = warm
        self.sweep = sweep
        self.fog = fog
        self.veil = veil
        self.bokeh_n = bokeh_n
        self.bokeh_big = bokeh_big
        self.particle_n = particle_n
        self.streak = streak

    def parallax(self, t, env):
        zf, zm, zb = self.zoom
        ph = 2 * math.pi * t / SLOW_PERIOD
        sx = math.sin(ph)
        sy = math.cos(ph)
        # 三层使用同向低幅位移，只保留轻微纵深差，避免相位交错造成相对跳动
        dxf = W * self.drift * sx * env
        dyf = H * self.drift * 0.42 * sy * env
        dxm = W * self.drift * 0.34 * sx * env
        dym = H * self.drift * 0.18 * sy * env
        dxb = -W * self.drift * 0.42 * sx * env
        dyb = -H * self.drift * 0.20 * sy * env
        back = shift_layer(LAYERS[2], zb, dxb, dyb, blur=3)
        mid = shift_layer(LAYERS[1], zm, dxm, dym)
        front = shift_layer(LAYERS[0], zf, dxf, dyf)
        frame = Image.alpha_composite(Image.new('RGBA', (W, H), (0, 0, 0, 0)), back)
        frame = Image.alpha_composite(frame, mid)
        frame = Image.alpha_composite(frame, front)
        return np.asarray(frame.convert('RGB')).astype(np.float32)

    def render(self, t):
        env = 0.96
        st = t / T
        arr = self.parallax(t, env)

        # 只保留极轻的整体呼吸，不做亮度脉冲，避免画面闪烁跳动
        arr *= 1.006

        light_mix = 0.50 + 0.50 * math.sin(2 * math.pi * st * T / LIGHT_PERIOD)
        arr = warm_band(arr, self.warm * env, st, light_mix)
        arr = cool_sweep(arr, st, self.sweep * env, light_mix)
        arr = soft_fog(arr, self.fog * env, 'mix')
        arr = translucent_veil(arr, self.veil * env)
        arr = vignette(arr)

        img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), 'RGB')
        img = draw_bokeh(img, env, st, self.seed, self.bokeh_n, big=self.bokeh_big)
        img = draw_orbit(img, env, st, self.seed + 1, self.particle_n, streak=self.streak)
        return img


VARIANTS = [
    Variant('012-smooth-light-calm', 6301, 0.008, (1.060, 1.040, 1.032), 0.38, 0.40, 0.28, 0.08, 18, False, 20, False),
    Variant('012-smooth-light-balance', 6302, 0.010, (1.058, 1.038, 1.030), 0.44, 0.48, 0.32, 0.10, 24, True, 26, True),
    Variant('012-smooth-light-soft', 6303, 0.012, (1.056, 1.036, 1.028), 0.48, 0.54, 0.36, 0.12, 28, True, 32, True),
]


def probe(path):
    res = subprocess.run([
        'ffprobe', '-v', 'error', '-show_entries',
        'format=duration,size,bit_rate:stream=index,codec_type,codec_name,codec_tag_string,width,height,nb_frames,avg_frame_rate,channels,sample_rate,bit_rate',
        '-of', 'json', str(path)
    ], capture_output=True, text=True, check=True)
    return json.loads(res.stdout)


def render_mp4(v: Variant):
    frame_dir = FRAMES / v.tag
    if frame_dir.exists():
        shutil.rmtree(frame_dir)
    frame_dir.mkdir(parents=True)

    for n in range(FRAMES_COUNT):
        frame = v.render(n / FPS)
        frame.save(frame_dir / f'frame_{n:04d}.png', compress_level=1)

    mp4 = OUT / f'character__{v.tag}__6s-720p-930k-hevc.mp4'
    cmd = [
        'ffmpeg', '-y', '-framerate', str(FPS), '-i', str(frame_dir / 'frame_%04d.png'),
        '-map', '0:v:0', '-an',
        '-c:v', 'hevc_nvenc', '-preset', 'p7', '-tune', 'hq', '-rc', 'cbr',
        '-b:v', TARGET_BITRATE, '-maxrate', MAX_BITRATE, '-bufsize', BUF_SIZE,
        '-cbr_padding', '1', '-rc-lookahead', '32', '-spatial-aq', '1',
        '-pix_fmt', 'yuv420p', '-b_ref_mode', 'middle', '-multipass', 'fullres',
        '-tag:v', 'hvc1', str(mp4)
    ]
    subprocess.run(cmd, check=True)
    shutil.rmtree(frame_dir, ignore_errors=True)

    meta = probe(mp4)
    video = next(s for s in meta['streams'] if s['codec_type'] == 'video')
    audio = [s for s in meta['streams'] if s['codec_type'] == 'audio']
    if audio:
        raise RuntimeError(f'{v.tag}: silent wallpaper should not carry an audio track')
    if video['codec_name'] != 'hevc' or video.get('codec_tag_string') != 'hvc1':
        raise RuntimeError(f'{v.tag}: not HEVC/hvc1')
    if int(video['nb_frames']) != FRAMES_COUNT:
        raise RuntimeError(f"{v.tag}: frames {video['nb_frames']} != {FRAMES_COUNT}")
    if int(video['width']) != W or int(video['height']) != H:
        raise RuntimeError(f'{v.tag}: resolution changed')
    if int(video['bit_rate']) > LIMIT_BPS:
        raise RuntimeError(f"{v.tag}: video bitrate {video['bit_rate']} over limit")
    if int(meta['format']['bit_rate']) > LIMIT_BPS:
        raise RuntimeError(f"{v.tag}: format bitrate {meta['format']['bit_rate']} over limit")
    subprocess.run(['ffmpeg', '-v', 'error', '-i', str(mp4), '-f', 'null', '-'], check=True)

    qa_dir = QA / v.tag
    qa_dir.mkdir(parents=True, exist_ok=True)
    thumbs = []
    for frac in (0.05, 0.30, 0.50, 0.70, 0.95):
        idx = min(FRAMES_COUNT - 1, int(round(frac * FRAMES_COUNT)))
        out = qa_dir / f'frame-{idx:03d}.png'
        subprocess.run([
            'ffmpeg', '-y', '-v', 'error', '-i', str(mp4),
            '-vf', f'select=eq(n\\,{idx})', '-frames:v', '1', str(out)
        ], check=True)
        thumbs.append(Image.open(out).resize((180, 101), Image.Resampling.LANCZOS))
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


def preview_frames():
    for v in VARIANTS:
        qa_dir = QA / v.tag
        qa_dir.mkdir(parents=True, exist_ok=True)
        for idx, frac in enumerate((0.10, 0.50, 0.90)):
            v.render(frac * T).save(qa_dir / f'preview-{idx}.png', compress_level=1)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    results = []
    for v in VARIANTS:
        print(f'== render {v.tag} ==', flush=True)
        results.append(render_mp4(v))
    RESULT.write_text(json.dumps({'source': str(SRC_IMAGE), 'results': results}, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    import sys
    if '--preview' in sys.argv:
        preview_frames()
    else:
        main()
