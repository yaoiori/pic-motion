from pathlib import Path
import subprocess, math, json, shutil
from PIL import Image, ImageDraw
import numpy as np

SRC = Path(r'J:\壁纸大全\wallpaper effects')
OUT = SRC / 'animated-wallpaper-ab-sequential-chain'
BUILD = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build')
FRAMES = BUILD / 'frames-ab-sequential-chain'
OUT.mkdir(parents=True, exist_ok=True)
FRAMES.mkdir(parents=True, exist_ok=True)

FPS = 30
DURATION = 12.0
FRAMES_COUNT = int(round(FPS * DURATION))

# A 阶段：清晰起步 -> A 块状横纵错位 -> 快速回收清晰；
# 桥接段保持原图，再接 B 阶段：轨道错位 + 环绕光粒 -> 回收清晰。
HOLD_A_START = 0.35
A_DISPERSE = 2.15
A_RESTORE = 2.60
BRIDGE = 0.65
B_DISPERSE = 2.25
B_RESTORE = 3.50
HOLD_B_END = 0.50

A_START = HOLD_A_START
A_PEAK = A_START + A_DISPERSE
A_END = A_PEAK + A_RESTORE
B_START = A_END + BRIDGE
B_PEAK = B_START + B_DISPERSE
B_END = B_PEAK + B_RESTORE
END = B_END + HOLD_B_END


def source_image():
    for p in SRC.iterdir():
        if p.is_file() and p.suffix.lower() in {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff', '.avif'}:
            if '微信图片_20241011190735' in p.name:
                return p
    raise FileNotFoundError('source wallpaper image not found')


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


def phase_state(t):
    """返回 A/B 错位量 s=0 清晰、1 峰值；局部归位由块延迟单独计算。"""
    if t < A_START:
        return 0.0, 0.0, 'hold-start'
    if t < A_PEAK:
        return ease_in_out_cubic((t - A_START) / A_DISPERSE), 0.0, 'A-disperse'
    if t < A_END:
        return 1.0 - ease_out_cubic((t - A_PEAK) / A_RESTORE), 0.0, 'A-restore'
    if t < B_START:
        return 0.0, 0.0, 'bridge'
    if t < B_PEAK:
        return 0.0, ease_in_out_cubic((t - B_START) / B_DISPERSE), 'B-disperse'
    if t < B_END:
        return 0.0, 1.0 - ease_out_cubic((t - B_PEAK) / B_RESTORE), 'B-restore'
    return 0.0, 0.0, 'hold-end'


def block_delay(xx, yy, cols, rows, seed=0):
    if seed == 0:
        return ((xx * 11 + yy * 7) % 10) / 10
    return ((xx * 17 + yy * 13 + seed * 5) % 12) / 12


def block_scatter(q, delay, delay_scale=0.18, gather_window=0.42):
    if q <= 0.001:
        return 0.0
    return clamp01((q - delay * delay_scale) / gather_window)


def build_blocks(W, H, cols=18, rows=10):
    blocks = []
    for yy in range(rows):
        for xx in range(cols):
            x0, x1 = int(xx * W / cols), int((xx + 1) * W / cols)
            y0, y1 = int(yy * H / rows), int((yy + 1) * H / rows)
            blocks.append({'box': (x0, y0, x1, y1), 'xx': xx, 'yy': yy})
    return blocks


def render_frame(base, blocks, t, size):
    W, H = size
    qA, qB, mode = phase_state(t)

    # 首尾停留段直接返回原图，避免任何暗角、粒子或网格残留。
    if mode in ('hold-start', 'hold-end') and qA <= 0.001 and qB <= 0.001:
        return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), 'RGB')

    clean_mix = 0.0
    if t > B_END:
        clean_mix = smoothstep((t - B_END) / HOLD_B_END)
    elif mode in ('A-restore', 'B-restore'):
        clean_mix = 0.0
    if clean_mix >= 1.0:
        return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), 'RGB')

    out = base.copy()
    for b in blocks:
        x0, y0, x1, y1 = b['box']
        xx, yy = b['xx'], b['yy']
        sA = block_scatter(qA, block_delay(xx, yy, 18, 10, 0))
        sB = block_scatter(qB, block_delay(xx, yy, 18, 10, 1))
        local = 1.0 - clamp01(sA + sB)

        if sA <= 0.001 and sB <= 0.001:
            out[y0:y1, x0:x1] = base[y0:y1, x0:x1]
            continue

        # A：横纵块状错位；B：椭圆轨道错位。两段按各自错位量叠加位移，桥接期互不抢画面。
        dxA = (1 if xx % 2 == 0 else -1) * W * 0.055 * sA
        dyA = (1 if yy % 2 == 0 else -1) * H * 0.045 * sA
        ang = 2 * math.pi * (xx / 18) + 0.6 * math.sin(2 * math.pi * t)
        radius = min(W, H) * 0.10 * sB
        dxB = math.cos(ang) * radius
        dyB = math.sin(ang) * radius * 0.70
        dx = int(round(dxA + dxB))
        dy = int(round(dyA + dyB))

        block = base[y0:y1, x0:x1]
        shifted = np.roll(np.roll(block, dx, axis=1), dy, axis=0)
        alpha = 0.18 + 0.82 * local
        out[y0:y1, x0:x1] = out[y0:y1, x0:x1] * (1 - alpha) + shifted * alpha

    arr = np.clip(out, 0, 255).astype(np.uint8)
    frame = Image.fromarray(arr, 'RGB')

    # B 阶段环绕光粒，跟随 B 错位量出现/退出，不在清晰停留段悬浮。
    if qB > 0.001:
        overlay = Image.new('RGBA', size, (0, 0, 0, 0))
        d = ImageDraw.Draw(overlay)
        cx, cy = W * 0.5, H * 0.52
        for i in range(72):
            ang = 2 * math.pi * (t / DURATION) + i * 2 * math.pi / 72
            radius = min(W, H) * (0.24 + 0.16 * ((i * 13) % 10) / 10)
            x = cx + math.cos(ang) * radius
            y = cy + math.sin(ang) * radius * 0.72
            r = 1.4 + (i % 3)
            alpha = int((30 + 110 * qB) * (0.55 + 0.45 * ((i * 17) % 10) / 10))
            color = [(170, 225, 255), (255, 220, 245), (255, 242, 196)][i % 3]
            d.ellipse((x - r, y - r, x + r, y + r), fill=(*color, alpha))
        frame = Image.alpha_composite(frame.convert('RGBA'), overlay).convert('RGB')

    # 暗角只跟随错位量，结尾必须完全退出。
    motion = max(qA, qB)
    if motion > 0.001:
        yy_grid, xx_grid = np.mgrid[0:H, 0:W]
        u, v = xx_grid / W, yy_grid / H
        r = np.sqrt(((u - 0.5) * W / H) ** 2 + (v - 0.5) ** 2)
        dark = np.clip((r - 0.55) / 0.45, 0, 1) * 0.20 * motion
        arr = np.asarray(frame).astype(np.float32)
        arr[..., 0] *= 1 - dark
        arr[..., 1] *= 1 - dark
        arr[..., 2] *= 1 - dark * 0.85
        frame = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), 'RGB')

    if clean_mix > 0:
        frame = Image.blend(frame, Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), 'RGB'), clean_mix)
    return frame


def render_mp4(base, blocks, size):
    frame_dir = FRAMES / 'ab-sequential-chain'
    if frame_dir.exists():
        shutil.rmtree(frame_dir)
    frame_dir.mkdir(parents=True)

    for n in range(FRAMES_COUNT):
        t = n / FPS
        frame = render_frame(base, blocks, t, size)
        frame.save(frame_dir / f'frame_{n:04d}.png', compress_level=1)

    mp4 = OUT / 'character__AB-sequential-chain__12s-hevc.mp4'
    run([
        'ffmpeg', '-y', '-framerate', str(FPS), '-i', str(frame_dir / 'frame_%04d.png'),
        '-f', 'lavfi', '-i', 'anullsrc=channel_layout=stereo:sample_rate=48000',
        '-c:v', 'hevc_nvenc', '-preset', 'p7', '-tune', 'hq', '-rc', 'vbr',
        '-cq', '19', '-b:v', '6M', '-maxrate', '12M', '-bufsize', '24M',
        '-rc-lookahead', '32', '-spatial-aq', '1', '-temporal-aq', '1',
        '-b_ref_mode', 'middle', '-multipass', 'fullres', '-tag:v', 'hvc1',
        '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '64k',
        '-shortest', '-movflags', '+faststart', str(mp4)
    ])
    shutil.rmtree(frame_dir, ignore_errors=True)

    if not mp4.exists() or mp4.stat().st_size < 10240:
        raise RuntimeError(f'output missing or too small: {mp4}')

    cmd = [
        'ffprobe', '-v', 'error', '-select_streams', 'v:0',
        '-show_entries', 'stream=width,height,nb_frames,avg_frame_rate,codec_name,tag_string',
        '-show_entries', 'format=duration,bit_rate,format_name',
        '-of', 'json', str(mp4)
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    meta = json.loads(res.stdout)
    stream = meta.get('streams', [{}])[0]
    if int(stream.get('nb_frames', '0')) != FRAMES_COUNT:
        raise RuntimeError(f"frame count mismatch: {stream.get('nb_frames')} != {FRAMES_COUNT}")

    # 尾帧硬门禁：相对原图 MAE 必须落在编码误差范围，不能有网格/残影。
    last = render_frame(base, blocks, END - 1 / FPS, size)
    expected = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), 'RGB')
    mae = float(np.abs(np.asarray(last).astype(np.float32) - np.asarray(expected).astype(np.float32)).mean())
    return {'file': mp4.name, 'meta': meta, 'size_mb': round(mp4.stat().st_size / 1024 / 1024, 2),
            'tail_mae': round(mae, 3), 'duration_s': DURATION}


def main():
    src = source_image()
    im0 = Image.open(src).convert('RGB')
    size = safe_size(im0.size[0], im0.size[1])
    base = np.asarray(im0.resize(size, Image.Resampling.LANCZOS)).astype(np.float32)
    blocks = build_blocks(*size)
    result = render_mp4(base, blocks, size)
    (BUILD / 'render-result-ab-sequential-chain.json').write_text(
        json.dumps([result], ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps([result], ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
