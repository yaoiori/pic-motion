from pathlib import Path
import subprocess, math, json, shutil, sys
from PIL import Image, ImageDraw, ImageFilter
import numpy as np

SRC = Path(r'J:\壁纸大全\wallpaper effects')
OUT = SRC / 'animated-wallpapers-parallax'
BUILD = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build')
FRAMES = BUILD / 'frames-parallax'
OUT.mkdir(parents=True, exist_ok=True)
FRAMES.mkdir(parents=True, exist_ok=True)
FPS = 30
DURATION = 8
FRAMES_COUNT = FPS * DURATION

# Extra crop so layer shifts never expose the source image edge.
LAYER_CROP = 1.22
SAT_PUNCH = 0.16
CON_PUNCH = 0.10


def run(cmd):
    print('+', ' '.join(str(x) for x in cmd), flush=True)
    subprocess.run([str(x) for x in cmd], check=True)


def load_image(path):
    return Image.open(path).convert('RGB')


def safe_size(w, h, max_w=1920, max_h=1200):
    ratio = min(max_w / w, max_h / h, 1.0)
    w2 = int(round(w * ratio / 2) * 2)
    h2 = int(round(h * ratio / 2) * 2)
    return w2, h2


def build_layers(im):
    """Create three transformed copies of the source with stable opacity masks.

    The previous contrast-based split tore detailed armor/face pixels into
    fragmented alpha holes. For wallpaper parallax, a safer approximation is:
    back = slightly blurred/recolored whole image; mid = full opaque base;
    front = a soft central subject halo with feathered alpha. The whole image
    remains visible, so there are no layer seams, edge gaps, or missing body parts.
    """
    W, H = im.size
    rgba = im.convert('RGBA')
    yy, xx = np.mgrid[0:H, 0:W]
    u = xx / W
    v = yy / H

    # Soft elliptical subject region; avoids hard rectangular layer boundaries.
    dx = (u - 0.56) / 0.52
    dy = (v - 0.52) / 0.62
    dist = np.sqrt(dx * dx + dy * dy)
    front_mask = np.clip((1.05 - dist) / 0.35, 0, 1)
    front_mask = np.asarray(Image.fromarray((front_mask * 255).astype(np.uint8), 'L')
                            .filter(ImageFilter.GaussianBlur(radius=18)), dtype=np.float32) / 255.0

    front = rgba.copy()
    front.putalpha(Image.fromarray((front_mask * 255).astype(np.uint8), 'L'))

    back = rgba.copy()
    back_layer = Image.alpha_composite(
        Image.new('RGBA', (W, H), (120, 145, 170, 255)),
        Image.eval(back, lambda x: x)
    )
    back_layer = back_layer.filter(ImageFilter.GaussianBlur(radius=4))
    return [front, rgba.copy(), back_layer]


def shift_layer(layer, W, H, zoom, dx, dy, blur=0):
    cw, ch = int(W * zoom), int(H * zoom)
    big = layer.resize((cw, ch), Image.Resampling.LANCZOS)
    if blur:
        big = big.filter(ImageFilter.GaussianBlur(radius=blur))
    canvas = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    canvas.paste(big, (int((W - cw) / 2 + dx), int((H - ch) / 2 + dy)), big)
    return canvas


def make_parallax_frame(layers, t, mode, size):
    W, H = size
    T = DURATION
    base = layers[1].convert('RGB').resize((W, H), Image.Resampling.LANCZOS)
    arr = np.asarray(base).astype(np.float32)

    pulse = 0.5 + 0.5 * math.sin(2 * math.pi * t / T)
    arr *= 1.0 + CON_PUNCH * pulse
    arr *= 1.0 + SAT_PUNCH * pulse

    yy, xx = np.mgrid[0:H, 0:W]
    u = xx / W
    v = yy / H

    if mode == 'A':
        # Front pushes in slightly; back drifts opposite direction.
        zoom_f, zoom_m, zoom_b = 1.045, 1.020, 0.985
        dxf = W * 0.038 * math.sin(2 * math.pi * t / T)
        dyf = H * 0.030 * math.cos(2 * math.pi * t / T + 0.4)
        dxm = W * 0.020 * math.cos(2 * math.pi * t / T + 0.8)
        dym = H * 0.012 * math.sin(2 * math.pi * t / T)
        dxb = -W * 0.032 * math.sin(2 * math.pi * t / T)
        dyb = -H * 0.018 * math.cos(2 * math.pi * t / T)
        warm = np.clip(1 - np.abs(u - (0.25 + 0.5 * pulse)) * 2.2, 0, 1)
        arr[..., 0] += warm * 28
        arr[..., 1] += warm * 14
        arr[..., 2] += warm * 5

    elif mode == 'B':
        zoom_f, zoom_m, zoom_b = 1.035, 1.015, 1.000
        dxf = W * 0.050 * math.cos(2 * math.pi * t / T + 1.1)
        dyf = H * 0.026 * math.sin(2 * math.pi * t / T)
        dxm = W * 0.026 * math.sin(2 * math.pi * t / T + 0.3)
        dym = H * 0.018 * math.cos(2 * math.pi * t / T + 0.9)
        dxb = -W * 0.045 * math.cos(2 * math.pi * t / T)
        dyb = H * 0.022 * math.sin(2 * math.pi * t / T + 1.4)
        for k in (0, 1):
            diag = u * 1.2 - v * 0.6
            pos = (t / T + k * 0.5) % 1.0
            band = np.clip(1 - np.abs(diag - (pos * 1.6 - 0.3)) * 2.1, 0, 1)
            arr[..., 0] += band * (14 + 8 * k)
            arr[..., 1] += band * (22 - 4 * k)
            arr[..., 2] += band * (28 - 3 * k)

    else:
        zoom_f, zoom_m, zoom_b = 1.050, 1.018, 0.975
        dxf = W * 0.034 * math.sin(2 * math.pi * t / T + 0.8)
        dyf = H * 0.034 * math.cos(2 * math.pi * t / T + 1.2)
        dxm = W * 0.018 * math.cos(2 * math.pi * t / T)
        dym = H * 0.015 * math.sin(2 * math.pi * t / T + 0.5)
        dxb = -W * 0.028 * math.sin(2 * math.pi * t / T + 1.7)
        dyb = -H * 0.024 * math.cos(2 * math.pi * t / T)
        r = np.sqrt((u - 0.5) ** 2 + (v - 0.5) ** 2)
        wave = 0.5 + 0.5 * np.sin(18 * r - 2 * math.pi * t / T)
        arr[..., 0] += wave * 18
        arr[..., 1] += wave * 8
        arr[..., 2] += (1 - wave) * 20

    arr = np.clip(arr, 0, 255).astype(np.uint8)
    base = Image.fromarray(arr, 'RGB').convert('RGBA')

    back = shift_layer(layers[2], W, H, zoom_b, dxb, dyb, blur=2)
    mid = shift_layer(layers[1], W, H, zoom_m, dxm, dym, blur=0)
    back = Image.alpha_composite(base, back)
    frame = Image.alpha_composite(back, mid)
    front = shift_layer(layers[0], W, H, zoom_f, dxf, dyf, blur=0)
    frame = Image.alpha_composite(frame, front)
    return frame.convert('RGB')


def draw_particles(im, t, mode, size):
    W, H = size
    overlay = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    rng = np.random.default_rng(42)
    count = {'A': 42, 'B': 64, 'C': 78}[mode]

    if mode == 'A':
        colors = [(255, 214, 140, 165), (255, 240, 210, 145), (210, 225, 255, 115)]
    elif mode == 'B':
        colors = [(125, 211, 252, 145), (196, 181, 253, 145), (153, 246, 228, 125), (253, 224, 171, 115)]
    else:
        colors = [(244, 114, 182, 155), (196, 181, 253, 155), (125, 211, 252, 145), (253, 224, 171, 135)]

    seeds = []
    for i in range(count):
        phase = rng.uniform(0, 2 * math.pi)
        speed = 0.05 + 0.035 * (i % 5)
        depth = 0.35 + 0.65 * ((i * 7) % 10) / 10
        seeds.append((phase, speed, depth, i % len(colors), 1.5 + (i % 5) * 0.8))

    for phase, speed, depth, ci, r0 in seeds:
        if mode == 'B':
            p = (speed * t / DURATION + phase / (2 * math.pi)) % 1.0
            x = (p * 1.2 - 0.1) * W
            y = (0.15 + 0.7 * p + 0.08 * math.sin(2 * math.pi * p + phase)) * H
        else:
            x = (0.5 + 0.38 * depth * math.sin(2 * math.pi * speed * t + phase)
                 + 0.05 * math.sin(2 * math.pi * 2 * t + phase)) * W
            y = (0.5 + 0.36 * depth * math.cos(2 * math.pi * speed * t + phase * 1.3)) * H
        r = r0 * depth
        color = colors[ci]
        d.ellipse((x - r, y - r, x + r, y + r), fill=color)
        if mode != 'A':
            sx = 18 * depth * math.cos(2 * math.pi * speed * t + phase)
            sy = 12 * depth * math.sin(2 * math.pi * speed * t + phase)
            d.line((x, y, x + sx, y + sy), fill=color, width=max(1, int(r / 2)))

    streak = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(streak)
    yy = H * (0.32 + 0.22 * math.sin(2 * math.pi * t / DURATION))
    sd.rectangle((0, yy, W, yy + 3), fill=(255, 255, 255, 30 if mode == 'A' else 24))
    overlay = Image.alpha_composite(overlay, streak)
    return Image.alpha_composite(im.convert('RGBA'), overlay).convert('RGB')


def render_video(src_path, stem, mode, idx):
    im0 = load_image(src_path)
    w0, h0 = im0.size
    W, H = safe_size(w0, h0)
    im = im0.resize((W, H), Image.Resampling.LANCZOS)
    layers = build_layers(im)

    frame_dir = FRAMES / f'{idx:02d}-{mode}'
    if frame_dir.exists():
        shutil.rmtree(frame_dir)
    frame_dir.mkdir(parents=True)
    for n in range(FRAMES_COUNT):
        t = n / FPS
        frame = make_parallax_frame(layers, t, mode, (W, H))
        frame = draw_particles(frame, t, mode, (W, H))
        frame.save(frame_dir / f'frame_{n:04d}.png', compress_level=1)
    mp4 = OUT / f'{stem}__{mode}.mp4'
    run([
        'ffmpeg', '-y', '-framerate', str(FPS), '-i', str(frame_dir / 'frame_%04d.png'),
        '-f', 'lavfi', '-i', 'anullsrc=channel_layout=stereo:sample_rate=48000',
        '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p',
        '-c:a', 'aac', '-shortest', '-movflags', '+faststart', str(mp4)
    ])
    shutil.rmtree(frame_dir, ignore_errors=True)
    return mp4


def probe(mp4):
    cmd = ['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
           'stream=width,height,nb_frames,avg_frame_rate,codec_name', '-show_entries',
           'format=duration,format_name', '-of', 'json', str(mp4)]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return json.loads(res.stdout)


def main():
    files = []
    for ext in ('.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff', '.avif'):
        files.extend(SRC.glob(f'*{ext}'))
    files = [p for p in files if p.parent == SRC]
    if '--sample' in sys.argv:
        files = files[:1]
    results = []
    for i, p in enumerate(files, 1):
        stem = ''.join(ch if ch.isalnum() or ch in '._- ' else '_' for ch in p.stem).strip()
        for mode in ('A', 'B', 'C'):
            mp4 = render_video(p, stem, mode, i)
            results.append({'file': mp4.name, 'meta': probe(mp4), 'size_mb': round(mp4.stat().st_size / 1024 / 1024, 2)})
    (BUILD / 'render-results-parallax.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
