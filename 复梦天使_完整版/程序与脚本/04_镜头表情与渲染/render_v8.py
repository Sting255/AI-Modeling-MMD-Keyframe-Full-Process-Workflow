from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import subprocess
import json
import os
import re
import time
import sys


tools = Path(__file__).resolve().parent
root = tools.parent
folder = root/'制作'
version = '第十版' if '--v10' in sys.argv else '第九版' if '--v9' in sys.argv else '第八版'
if '--v11' in sys.argv:
    version = '第十一版'
if '--v12' in sys.argv:
    version = '第十二版'
if '--v13' in sys.argv:
    version = '第十三版'
if '--v14' in sys.argv:
    version = '第十四版'
if '--v15' in sys.argv:
    version = '第十五版'
if '--v16' in sys.argv:
    version = '第十六版'
if '--v17' in sys.argv:
    version = '第十七版'
toon = '--toon' in sys.argv
if toon and version != '第十七版':
    raise ValueError('--toon 需要 --v17')
edition = f'{version}_三渲二' if toon else version
work = folder/f'渲染检查_{edition}'
work.mkdir(exist_ok=True)
blender = tools/'blender-5.2.3-windows-x64'/'blender.exe'
project = folder/f'复梦天使_分镜_60fps_{version}.blend'
chinese = version in ('第十版','第十一版','第十二版','第十三版','第十四版','第十五版','第十六版','第十七版')
if chinese:
    from music_v10 import master
    source = master
else:
    source = next((root/'动作参考').glob('*35683241822.mp4'))
movie = folder/f'复梦天使_成片_60fps_{edition}.mp4'
fixed = '--fixed' in sys.argv
if fixed:
    work = work/'固定机位'
    work.mkdir(exist_ok=True)
    project = folder/f'复梦天使_全曲_60fps_{version}.blend'
    movie = folder/f'复梦天使_固定机位_60fps_{edition}.mp4'
os.environ.update(OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
ffmpeg = ['ffmpeg','-hide_banner','-nostats','-loglevel','error','-xerror']


def frames(path, decode=False):
    if not path.is_file():
        return 0
    codec = [] if decode else ['-c:v', 'copy']
    check = subprocess.run([*ffmpeg,'-i',str(path),'-map','0:v',*codec,'-progress','pipe:1',
                            '-f','null','-'], capture_output=True)
    counts = re.findall(rb'^frame=(\d+)', check.stdout, re.M)
    if check.returncode or not counts:
        return 0
    return int(counts[-1])


def audio_hash(path):
    result = subprocess.run([*ffmpeg, '-i', str(path), '-map', '0:a:0', '-c:a', 'copy',
                             '-f', 'hash', '-hash', 'sha256', '-'], check=True, capture_output=True,
                            text=True)
    return result.stdout.strip().removeprefix('SHA256=')


def verify(path):
    result = subprocess.run(['ffmpeg','-nostats','-hide_banner','-xerror','-i',str(path),'-map','0:v','-map','0:a',
                             '-vf','scale=320:180,blackdetect=d=0.35:pix_th=0.09,freezedetect=n=-55dB:d=1.5',
                             '-af','volumedetect','-progress','pipe:1','-f','null','-'],capture_output=True,
                            encoding='utf-8',errors='replace')
    print(result.stderr,flush=True)
    result.check_returncode()
    counts = re.findall(r'^frame=(\d+)',result.stdout,re.M)
    header = result.stderr.split('Stream mapping:')[0]
    video = re.search(r'Stream #0:\d+.*Video: (.+)',header)
    audio = re.search(r'Stream #0:\d+.*Audio: (.+)',header)
    duration = re.search(r'Duration: ([\d:.]+)',header)
    if not counts or int(counts[-1]) != 11446 or not video or not audio or not duration:
        raise ValueError('全片帧数、音视频流或时长检查失败')
    if '1920x1080' not in video[1] or not re.search(r'\b60 fps\b',video[1]):
        raise ValueError('全片分辨率或帧率检查失败')
    soundtrack = audio_hash(path)
    if chinese and soundtrack != audio_hash(source):
        raise ValueError('成片音轨与母带不一致')
    if chinese and not re.search(r'\b48000 Hz, stereo\b', audio[1]):
        raise ValueError('成片需要 48 kHz 立体声音轨')
    events = [line.strip() for line in result.stderr.splitlines() if 'black_start:' in line or 'freeze_start:' in line]
    peak = re.search(r'max_volume: ([\d.−+-]+) dB',result.stderr)
    average = re.search(r'mean_volume: ([\d.−+-]+) dB',result.stderr)
    if events or not peak or float(peak[1]) < -50:
        raise ValueError('检测到黑场、冻结或静音')
    report = dict(file=movie.name, decoded_frames=int(counts[-1]), duration=duration[1],
                  video=video[1], audio=audio[1], mean_db=float(average[1]) if average else None,
                  peak_db=float(peak[1]), black_or_freeze=events, audio_sha256=soundtrack, bytes=path.stat().st_size)
    (work/'成片解码验收.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    return report


def segment(start):
    stop = min(start+599,11446)
    part = work/f'part_{start:04d}_{stop:04d}.mp4'
    for attempt in range(4):
        if frames(part, decode=True) == stop-start+1:
            print('Verified',stop,flush=True)
            return part
        if attempt == 3:
            break
        print(time.strftime('%H:%M:%S'),part.name,attempt+1,flush=True)
        result = subprocess.run([str(blender),'-b',str(project),
                                 *(['-t','4'] if '--parallel' in sys.argv else []),'--python-exit-code','1','-P',
                                 str(tools/'concert.py'),'--',*(['--fixed'] if fixed else []),
                                 *(['--v12'] if version == '第十二版' else []),
                                 *(['--v13'] if version == '第十三版' else []),
                                 *(['--v14'] if version == '第十四版' else []),
                                 *(['--v15'] if version == '第十五版' else []),
                                 *(['--v16'] if version == '第十六版' else []),
                                 *(['--v17'] if version == '第十七版' else []),
                                 *(['--toon'] if toon else []),
                                 '--movie',str(start),str(stop)],cwd=root)
        if result.returncode:
            time.sleep(3)
    raise RuntimeError(part.name)


def render():
    starts = range(1,11447,600)
    if '--parallel' in sys.argv:
        with ThreadPoolExecutor(max_workers=2) as pool:
            parts = list(pool.map(segment, starts))
    else:
        parts = [segment(start) for start in starts]
    listing = work/'segments.ffconcat'
    listing.write_text('ffconcat version 1.0\n'+''.join(f'file {part.name}\n' for part in parts),encoding='ascii')
    pending = work/'mux.mp4'
    subprocess.run([*ffmpeg,'-y','-f','concat','-safe','0','-i',str(listing),'-i',str(source),
                    '-map','0:v','-map','1:a','-map_metadata','-1','-c','copy','-movflags','+faststart',
                    *([] if chinese else ['-shortest']),str(pending)],check=True)
    if frames(pending)!=11446:
        raise RuntimeError('frame count')
    if chinese and not fixed:
        verify(pending)
    else:
        subprocess.run(['ffmpeg','-nostats','-hide_banner','-xerror','-i',str(pending),'-map','0:v','-map','0:a',
                        '-vf','scale=320:180,blackdetect=d=0.35:pix_th=0.09,freezedetect=n=-55dB:d=1.5',
                        '-af','volumedetect','-f','null','-'],check=True)
    pending.replace(movie)
    print('Completed',movie,flush=True)


if __name__=='__main__':
    if '--verify-only' in sys.argv:
        print(verify(movie),flush=True)
    else:
        render()
