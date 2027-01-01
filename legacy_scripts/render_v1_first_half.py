import importlib.util, subprocess, json, shutil, sys
from pathlib import Path
from PIL import Image, ImageDraw
import numpy as np

BUILD = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build')
spec = importlib.util.spec_from_file_location('ten', BUILD / 'render_multi_effect_ten_slow.py')
ten = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ten)

# 8 秒前半段：只保留 block / fluid / petal，去掉 orbit / breeze
DURATION = 8.0
FPS = ten.FPS
FRAMES_COUNT = int(round(FPS * DURATION))
SEGMENT = DURATION / 3.0
FADE = 1.0
NAME = '1-block-fluid-petal-first-half'
SCHEDULE = ['block', 'fluid', 'petal']
SEED = 1101

# 让 render_frame 按 8 秒口径计算分段权重和首尾包络
ten.DURATION = DURATION
ten.SEGMENT = SEGMENT
ten.FADE = FADE

OUT = ten.OUT
FRAMES = BUILD / 'frames-v1-first-half'
QA = BUILD / 'qa-v1-first-half'
OUT.mkdir(parents=True, exist_ok=True)
FRAMES.mkdir(parents=True, exist_ok=True)
QA.mkdir(parents=True, exist_ok=True)

base, size, src = ten.load_base()

frame_dir = FRAMES / NAME
if frame_dir.exists():
    shutil.rmtree(frame_dir)
frame_dir.mkdir(parents=True)

for n in range(FRAMES_COUNT):
    t = n / FPS
    frame = ten.render_frame(base, SCHEDULE, SEED, t, size)
    frame.save(frame_dir / f'frame_{n:04d}.png', compress_level=1)

mp4 = OUT / 'character__1-block-fluid-petal__8s-720p-900k-hevc.mp4'
cmd = [
    'ffmpeg', '-y', '-framerate', str(FPS), '-i', str(frame_dir / 'frame_%04d.png'),
    '-f', 'lavfi', '-i', 'anullsrc=channel_layout=stereo:sample_rate=48000',
    '-map', '0:v:0', '-map', '1:a?',
    '-c:v', 'hevc_nvenc', '-preset', 'p7', '-tune', 'hq', '-rc', 'vbr',
    '-b:v', ten.TARGET_BITRATE, '-maxrate', ten.MAX_BITRATE, '-bufsize', ten.BUF_SIZE,
    '-rc-lookahead', '32', '-spatial-aq', '1', '-pix_fmt', 'yuv420p',
    '-b_ref_mode', 'middle', '-multipass', 'fullres', '-tag:v', 'hvc1',
    '-c:a', 'aac', '-b:a', '32k', '-shortest', str(mp4)
]
subprocess.run(cmd, check=True)
shutil.rmtree(frame_dir, ignore_errors=True)

if not mp4.exists() or mp4.stat().st_size < 10240:
    raise RuntimeError(f'output missing or too small: {mp4}')

meta = ten.probe(mp4)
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
if int(video['bit_rate']) > ten.VIDEO_BITRATE_LIMIT:
    raise RuntimeError(f"video bitrate over 1100k: {video['bit_rate']}")
if int(meta['format']['bit_rate']) > ten.FORMAT_BITRATE_LIMIT:
    raise RuntimeError(f"format bitrate over 1100k: {meta['format']['bit_rate']}")

subprocess.run(['ffmpeg', '-v', 'error', '-i', str(mp4), '-f', 'null', '-'], check=True)

# QA 联系表 + 结尾 0.5 秒运动差
qa_dir = QA / NAME
qa_dir.mkdir(parents=True, exist_ok=True)
qa_indices = [0, 24, 48, 96, 144, 192, 239]
labels = ['0s', '0.8s', '1.6s', '3.2s', '4.8s', '6.4s', '7.97s']
thumbs = []
for idx in qa_indices:
    frame_path = qa_dir / f'frame-{idx:03d}.png'
    ten.extract_frame(mp4, idx, frame_path)
    thumbs.append(Image.open(frame_path).resize((180, 101), Image.Resampling.LANCZOS))

last_prev = qa_dir / 'frame-225.png'
last_last = qa_dir / 'frame-239.png'
ten.extract_frame(mp4, 225, last_prev)
ten.extract_frame(mp4, 239, last_last)
diff_prev = np.asarray(Image.open(last_prev).convert('RGB')).astype(np.float32)
diff_last = np.asarray(Image.open(last_last).convert('RGB')).astype(np.float32)
motion_mae = float(np.abs(diff_last - diff_prev).mean())

sheet = Image.new('RGB', (180 * len(thumbs), 126), 'white')
draw = ImageDraw.Draw(sheet)
for i, thumb in enumerate(thumbs):
    sheet.paste(thumb, (i * 180, 25))
    draw.text((i * 180 + 5, 5), f'{NAME[:18]} {labels[i]}', fill='black')
contact = qa_dir / 'contact.jpg'
sheet.save(contact, quality=92)

result = {
    'file': mp4.name,
    'schedule': SCHEDULE,
    'meta': meta,
    'size_mb': round(mp4.stat().st_size / 1024 / 1024, 2),
    'last_0_5s_motion_mae': round(motion_mae, 3),
    'contact': str(contact)
}
print(json.dumps(result, ensure_ascii=False, indent=2))
