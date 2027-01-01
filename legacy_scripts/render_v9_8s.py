import importlib.util, subprocess, json, shutil, math
from pathlib import Path
from PIL import Image, ImageDraw
import numpy as np

BUILD = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build')
spec = importlib.util.spec_from_file_location('ten', BUILD / 'render_multi_effect_ten_slow.py')
ten = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ten)

# 变体9 确定性重制 8 秒版：沿用原 16s 时间轴上 0~8s 的调度与种子，不裁剪原片
NAME = '9-breeze-glitch-fluid-petal-mirror'
SCHEDULE = ['breeze', 'glitch', 'fluid', 'petal', 'mirror']
SEED = 1909
DURATION = 8.0
FPS = ten.FPS
FRAMES_COUNT = int(round(FPS * DURATION))

OUT = ten.OUT
FRAMES = BUILD / 'frames-v9-8s'
QA = BUILD / 'qa-v9-8s'
OUT.mkdir(parents=True, exist_ok=True)
FRAMES.mkdir(parents=True, exist_ok=True)
QA.mkdir(parents=True, exist_ok=True)

base, size, src = ten.load_base()
# 保持原 16s 调度参数，保证 0~8s 与原片逐帧一致
ten.DURATION = 16.0
ten.SEGMENT = 3.2
ten.FADE = 1.25

frame_dir = FRAMES / NAME
if frame_dir.exists():
    shutil.rmtree(frame_dir)
frame_dir.mkdir(parents=True)

for n in range(FRAMES_COUNT):
    t = n / FPS
    frame = ten.render_frame(base, SCHEDULE, SEED, t, size)
    frame.save(frame_dir / f'frame_{n:04d}.png', compress_level=1)

mp4 = OUT / 'character__9-breeze-glitch-fluid-petal-mirror__8s-720p-900k-hevc.mp4'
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
assert video['codec_name'] == 'hevc' and video.get('codec_tag_string') == 'hvc1'
assert int(video['nb_frames']) == FRAMES_COUNT
assert int(video['width']) == size[0] and int(video['height']) == size[1]
assert len(audio) == 1
assert int(video['bit_rate']) < ten.VIDEO_BITRATE_LIMIT
assert int(meta['format']['bit_rate']) < ten.FORMAT_BITRATE_LIMIT
subprocess.run(['ffmpeg', '-v', 'error', '-i', str(mp4), '-f', 'null', '-'], check=True)

qa_dir = QA / NAME
qa_dir.mkdir(parents=True, exist_ok=True)
qa_indices = [0, 48, 96, 144, 192, 239]
labels = ['0s', '1.6s', '3.2s', '4.8s', '6.4s', '7.97s']
thumbs = []
for idx in qa_indices:
    fp = qa_dir / f'frame-{idx:03d}.png'
    ten.extract_frame(mp4, idx, fp)
    thumbs.append(Image.open(fp).resize((180, 101), Image.Resampling.LANCZOS))

# 结尾 0.5s 运动校验（227 vs 239）
ten.extract_frame(mp4, 227, qa_dir / 'frame-227.png')
ten.extract_frame(mp4, 239, qa_dir / 'frame-239.png')
d1 = np.asarray(Image.open(qa_dir / 'frame-227.png').convert('RGB')).astype(np.float32)
d2 = np.asarray(Image.open(qa_dir / 'frame-239.png').convert('RGB')).astype(np.float32)
motion = float(np.abs(d2 - d1).mean())

# 与原片同帧比对，确认确定性一致（允许编码噪声）
orig = ten.OUT / 'character__9-breeze-glitch-fluid-petal-mirror__16s-720p-900k-hevc.mp4'
compare = {}
for idx in [0, 96, 192, 239]:
    op = qa_dir / f'orig-{idx}.png'
    ten.extract_frame(orig, idx, op)
    rp = qa_dir / f'frame-{idx:03d}.png'
    a = np.asarray(Image.open(op).convert('RGB')).astype(np.float32)
    b = np.asarray(Image.open(rp).convert('RGB')).astype(np.float32)
    compare[idx] = round(float(np.abs(a - b).mean()), 3)

sheet = Image.new('RGB', (180 * len(thumbs), 126), 'white')
draw = ImageDraw.Draw(sheet)
for i, thumb in enumerate(thumbs):
    sheet.paste(thumb, (i * 180, 25))
    draw.text((i * 180 + 5, 5), f'{NAME[:18]} {labels[i]}', fill='black')
contact = qa_dir / 'contact.jpg'
sheet.save(contact, quality=92)

result = {
    'file': mp4.name,
    'frames': FRAMES_COUNT,
    'video_kbps': round(int(video['bit_rate']) / 1000, 1),
    'format_kbps': round(int(meta['format']['bit_rate']) / 1000, 1),
    'size_mb': round(mp4.stat().st_size / 1024 / 1024, 2),
    'last_0_5s_motion_mae': round(motion, 3),
    'vs_orig_frame_mae': compare,
    'contact': str(contact)
}
print(json.dumps(result, ensure_ascii=False, indent=2))
