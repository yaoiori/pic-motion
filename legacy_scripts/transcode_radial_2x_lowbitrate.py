from pathlib import Path
import subprocess, json, shutil
import numpy as np
from PIL import Image

SRC_DIR = Path(r'D:\静图变动图\videos\02-粒子弧线与花瓣碎片\径向碎片扩散回收版')
BACKUP = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build\source-backup-radial-2x')
SRC = BACKUP / 'character__2-radial-shatter__10s-1000k.mp4'
CURRENT = SRC_DIR / 'character__2-radial-shatter__5s-2x-hevc.mp4'
HQ_BACKUP = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build\high-quality-hevc-backup-radial-2x')
BUILD = Path(r'C:\Users\Administrator\DoubaoWork\chats\2026-12-11\new-chat-1\wallpaper-build')
STAGE = BUILD / 'speed2-lowbitrate-radial'
OUT = STAGE / 'character__2-radial-shatter__5s-2x-hevc-1100k.mp4'
LOG = BUILD / 'radial-2x-lowbitrate-transcode.log'

TARGET_DURATION = 10.0 / 2.0
MAX_VIDEO_BITRATE = 1_100_000
TOLERANCE = 0.12


def probe(path):
    res = subprocess.run([
        'ffprobe', '-v', 'error', '-show_entries',
        'format=duration,size,bit_rate,format_name:stream=index,codec_type,codec_name,codec_tag_string,width,height,nb_frames,avg_frame_rate,channels,sample_rate,bit_rate',
        '-of', 'json', str(path)
    ], capture_output=True, text=True, check=True)
    return json.loads(res.stdout)


def extract_last_frame(video: Path, out: Path):
    subprocess.run([
        'ffmpeg', '-v', 'error', '-sseof', '-0.034', '-i', str(video),
        '-frames:v', '1', '-y', str(out)
    ], check=True)


def main():
    if not SRC.exists():
        raise FileNotFoundError(SRC)
    STAGE.mkdir(parents=True, exist_ok=True)
    HQ_BACKUP.mkdir(parents=True, exist_ok=True)

    src_meta = probe(SRC)
    src_video = next(s for s in src_meta['streams'] if s['codec_type'] == 'video')
    src_audio = [s for s in src_meta['streams'] if s['codec_type'] == 'audio']
    src_subs = [s for s in src_meta['streams'] if s['codec_type'] == 'subtitle']

    if OUT.exists():
        OUT.unlink()

    cmd = [
        'ffmpeg', '-y', '-i', str(SRC),
        '-map', '0:v:0', '-map', '0:a?', '-map', '0:s?',
        '-vf', 'setpts=0.5*PTS,fps=30',
        '-af', 'atempo=2.0',
        '-c:v', 'hevc_nvenc', '-preset', 'p7', '-tune', 'hq', '-rc', 'vbr',
        '-b:v', '1000k', '-maxrate', '1100k', '-bufsize', '1800k',
        '-rc-lookahead', '32', '-spatial-aq', '1',
        '-b_ref_mode', 'middle', '-multipass', 'fullres', '-tag:v', 'hvc1',
        '-c:a', 'aac', '-b:a', '64k',
        '-c:s', 'mov_text', str(OUT)
    ]
    with LOG.open('w', encoding='utf-8') as log:
        proc = subprocess.run([str(x) for x in cmd], stdout=log, stderr=subprocess.STDOUT, text=True)
        if proc.returncode != 0:
            raise RuntimeError(f'ffmpeg failed, see {LOG}')

    out_meta = probe(OUT)
    out_video = next(s for s in out_meta['streams'] if s['codec_type'] == 'video')
    out_audio = [s for s in out_meta['streams'] if s['codec_type'] == 'audio']
    out_subs = [s for s in out_meta['streams'] if s['codec_type'] == 'subtitle']

    duration = float(out_meta['format']['duration'])
    video_bitrate = int(out_video.get('bit_rate') or out_meta['format']['bit_rate'])
    if abs(duration - TARGET_DURATION) > TOLERANCE:
        raise RuntimeError(f'duration mismatch: {duration} != {TARGET_DURATION}')
    if out_video['codec_name'] != 'hevc' or out_video.get('codec_tag_string') != 'hvc1':
        raise RuntimeError('output is not HEVC/hvc1')
    if int(out_video['width']) != int(src_video['width']) or int(out_video['height']) != int(src_video['height']):
        raise RuntimeError('resolution changed')
    if int(out_video.get('nb_frames', '0')) != 150:
        raise RuntimeError(f"frame count mismatch: {out_video.get('nb_frames')} != 150")
    if len(out_audio) != len(src_audio):
        raise RuntimeError(f'audio track count changed: {len(src_audio)} -> {len(out_audio)}')
    if len(out_subs) != len(src_subs):
        raise RuntimeError(f'subtitle track count changed: {len(src_subs)} -> {len(out_subs)}')
    if video_bitrate > MAX_VIDEO_BITRATE:
        raise RuntimeError(f'video bitrate exceeds limit: {video_bitrate} > {MAX_VIDEO_BITRATE}')

    subprocess.run(['ffmpeg', '-v', 'error', '-i', str(OUT), '-f', 'null', '-'], check=True)

    src_last = STAGE / 'src-last.png'
    out_last = STAGE / 'out-last.png'
    extract_last_frame(SRC, src_last)
    extract_last_frame(OUT, out_last)
    a = np.asarray(Image.open(src_last).convert('RGB').resize((1918, 1080))).astype(np.float32)
    b = np.asarray(Image.open(out_last).convert('RGB').resize((1918, 1080))).astype(np.float32)
    tail_mae = float(np.abs(a - b).mean())

    # 门禁通过后，备份当前高码率版本，再把低码率成片放入原文件夹。
    if CURRENT.exists():
        backup_current = HQ_BACKUP / CURRENT.name
        if backup_current.exists():
            backup_current.unlink()
        shutil.move(str(CURRENT), str(backup_current))
    final_path = SRC_DIR / OUT.name
    shutil.copy2(OUT, final_path)

    final_meta = probe(final_path)
    final_video = next(s for s in final_meta['streams'] if s['codec_type'] == 'video')
    final_bitrate = int(final_video.get('bit_rate') or final_meta['format']['bit_rate'])
    if final_video['codec_name'] != 'hevc' or final_video.get('codec_tag_string') != 'hvc1':
        raise RuntimeError('final replacement is not HEVC/hvc1')
    if final_bitrate > MAX_VIDEO_BITRATE:
        raise RuntimeError(f'final video bitrate exceeds limit: {final_bitrate} > {MAX_VIDEO_BITRATE}')
    subprocess.run(['ffmpeg', '-v', 'error', '-i', str(final_path), '-f', 'null', '-'], check=True)

    result = {
        'source_backup': str(SRC),
        'previous_high_quality_backup': str(HQ_BACKUP / CURRENT.name) if CURRENT.exists() else None,
        'final_output': str(final_path),
        'source_meta': src_meta,
        'output_meta': out_meta,
        'target_duration_s': TARGET_DURATION,
        'max_video_bitrate': MAX_VIDEO_BITRATE,
        'tail_mae_vs_source_last': round(tail_mae, 3),
        'size_bytes': final_path.stat().st_size,
    }
    (BUILD / 'radial-2x-lowbitrate-result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
