import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import json
from pathlib import Path
import subprocess

import numpy as np
from native_review import BASE, FFMPEG, MASTER, check_timing, inspect_video, read_video


TOOLS = Path(__file__).resolve().parent
BLENDER = TOOLS / 'blender-5.2.3-windows-x64' / 'blender.exe'
FULL = BASE / '全曲'
PARTS = FULL / '正式渲染'
SCENE = 'physics.blend'
STYLE = []
COUNT = 11446
SPANS = [(start, min(start+599, COUNT)) for start in range(1, COUNT+1, 600)]


def clip(span):
    start, stop = span
    return PARTS / f'part_{start:04d}_{stop:04d}.mp4'


def records(span):
    start, stop = span
    path = clip(span)
    check_timing(path, stop-start+1, 60, '1920x1080')
    with path.with_suffix('.csv').open(encoding='utf-8-sig', newline='') as stream:
        rows = list(csv.DictReader(stream))
    actors = {row['actor'] for row in rows}
    expected = {(frame, actor) for frame in range(start, stop+1) for actor in actors}
    if len(actors) != 3 or len(rows) != len(expected) or expected != {
            (int(row['frame']), row['actor']) for row in rows}:
        raise ValueError(path)
    return rows


def render(span):
    path = clip(span)
    if not path.exists():
        print('Rendering', span, flush=True)
        with path.with_suffix('.log').open('wb') as log:
            subprocess.run([BLENDER, '-b', FULL/SCENE, '-t', '4', '--python-exit-code', '1',
                            '-P', TOOLS/'concert.py', '--', '--toon', *STYLE, '--audit', '--movie',
                            *map(str, span), '--clip-dir', PARTS], stdout=log, stderr=subprocess.STDOUT,
                           check=True)
    records(span)
    print('Validated', span, flush=True)


def deliver():
    rows = [row for span in SPANS for row in records(span)]
    with (PARTS/'全曲网格.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    playlist = PARTS/'视频分段.txt'
    playlist.write_text(''.join(f"file '{clip(span).name}'\n" for span in SPANS), encoding='utf8')
    pending = PARTS/'合成待验.mp4'
    subprocess.run([*FFMPEG, '-y', '-f', 'concat', '-safe', '1', '-i', playlist, '-i', MASTER,
                    '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '320k',
                    '-af', f'atrim=end_sample={COUNT*800}', '-movflags', '+faststart', pending], check=True)
    check_timing(pending, COUNT, 60, '1920x1080')
    suspects = inspect_video(pending, [0, COUNT])
    def audio(path):
        return np.frombuffer(read_video(path, '-map', '0:a:0', '-ar', '48000', '-ac', '2',
                                        '-f', 'f32le'), '<f4').reshape(-1, 2)
    source = audio(MASTER)[:COUNT*800]
    result = audio(pending)
    if len(source) != COUNT*800 or not len(source) <= len(result) < len(source)+1024:
        raise ValueError((len(source), len(result)))
    similarity = [float(np.corrcoef(first.ravel(), second.ravel())[0, 1]) for first, second in zip(
        np.array_split(source, 19), np.array_split(result[:len(source)], 19))]
    if not np.isfinite(similarity).all() or min(similarity) < .95:
        raise ValueError(similarity)
    report = dict(frames=COUNT, suspect_frames=suspects, audio_samples=len(result),
                  correlations=similarity, actor_frames=len(rows))
    (PARTS/'合成验收.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    if suspects:
        raise ValueError(suspects)
    pending.replace(FULL/'成片.mp4')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--workers', type=int, default=2)
    parser.add_argument('--work-dir', type=Path, default=FULL)
    parser.add_argument('--scene', default='physics.blend')
    parser.add_argument('--render-only', action='store_true')
    parser.add_argument('--final', action='store_true')
    parser.add_argument('--trim-curtain', action='store_true')
    args = parser.parse_args()
    FULL = args.work_dir
    SCENE = args.scene
    if args.final:
        STYLE = ['--final', '--ss']
    if args.trim_curtain:
        if not args.final:
            parser.error('--trim-curtain requires --final')
        STYLE.append('--trim-curtain')
    PARTS = FULL/('渲染' if args.final else '正式渲染')
    PARTS.mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(render, SPANS))
    if not args.render_only:
        deliver()
