"""Run with --test for a one-second rehearsal, --verify for an existing delivery."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np

from native_delivery import COUNT, SPANS
from native_review import BASE, FFMPEG, MASTER, ROOT, check_timing, inspect_video, read_video


FINAL = BASE/'最终交付'
SOURCE, = (ROOT/'动作参考').glob('*35683241822.mp4')
NAMES = ('01_复梦天使_MMD最终版.mp4', '02_复梦天使_左MMD右原片.mp4',
         '03_复梦天使_右下角原片.mp4')
SIZE = '1920x1080'
COLOR = ['-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709',
         '-color_range', 'tv']
NVENC = '-c:v h264_nvenc -preset p6 -tune hq -rc vbr -cq 15 -b:v 0 -multipass qres -spatial-aq 1 -bf 3'.split()
CPU = '-c:v libx264 -preset fast -crf 15'.split()
LAYOUT = (
    '[0:v]settb=1/60,setpts=N,split[left][stage];[1:v]settb=1/60,setpts=N,split[right][ref];'
    '[left][right]hstack,drawbox=x=1919:y=0:w=2:h=ih:c=0x161320@0.65:t=fill[wide];'
    '[stage]drawbox=x=1122:y=618:w=780:h=444:c=0x141020@0.78:t=fill[canvas];'
    '[ref]scale=768:432:flags=lanczos[small];[canvas][small]overlay=1128:624[pip]'
)


def run(*args):
    subprocess.run([*FFMPEG, '-y', *args], check=True)


def part(folder, span):
    return folder/f'part_{span[0]:04d}_{span[1]:04d}.mp4'


def write_rows(path, rows):
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def rehearsal(folder, spans):
    original = part(BASE/'运镜版/全曲/正式渲染', SPANS[0])
    with original.with_suffix('.csv').open(encoding='utf-8-sig') as stream:
        rows = list(csv.DictReader(stream))
    for start, end in spans:
        path = part(folder, (start, end))
        run('-ss', str((start-1)/60), '-i', original, '-frames:v', str(end-start+1),
            '-an', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '12', *COLOR, path)
        write_rows(path.with_suffix('.csv'), [row for row in rows if start <= int(row['frame']) <= end])


def inputs(folder, spans, work):
    check_timing(SOURCE, COUNT, 60, SIZE)
    rows, files = [], []
    actors = None
    for start, end in spans:
        path = part(folder, (start, end))
        check_timing(path, end-start+1, 60, SIZE)
        files.append(f"file '{path.as_posix()}'\nduration {(end-start+1)/60:.9f}\n")
        with path.with_suffix('.csv').open(encoding='utf-8-sig', newline='') as stream:
            reader = csv.DictReader(stream)
            if rows and reader.fieldnames != list(rows[0]):
                raise ValueError(f'CSV 列不一致 {path}')
            batch = list(reader)
        if actors is None:
            actors = {row['actor'] for row in batch}
        expected = {(frame, actor) for frame in range(start, end+1) for actor in actors}
        if len(actors) != 3 or not all(actors) or len(batch) != len(expected) or expected != {
                (int(row['frame']), row['actor']) for row in batch}:
            raise ValueError(f'三人记录缺失、重复或越界 {path}')
        rows.extend(batch)
    write_rows(work/'全曲网格.csv', rows)
    summary = {}
    for key in rows[0].keys() - {'frame', 'actor'}:
        values = np.array([float(row[key]) for row in rows])
        if not np.isfinite(values).all() or values.min() < 0:
            raise ValueError(key)
        peak = rows[values.argmax()]
        summary[key] = dict(total=float(values.sum()), nonzero=int(np.count_nonzero(values)),
                            peak=float(values.max()), frame=int(peak['frame']), actor=peak['actor'])
    playlist = work/'segments.txt'
    playlist.write_text(''.join(files), encoding='utf8')
    return ['-f', 'concat', '-safe', '0', '-i', playlist], summary


def encode(clips, paths, count, work, software):
    audio = work/'master.m4a'
    run('-i', MASTER, '-af', f'atrim=end_sample={count*800}', '-ar', '48000', '-ac', '2',
        '-c:a', 'aac', '-b:a', '320k', '-movie_timescale', '48000', audio)
    common = ['-c:a', 'copy', '-movflags', '+faststart', '-video_track_timescale', '60000',
              '-movie_timescale', '48000', '-bsf:v',
              'h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1']
    run(*clips, '-i', audio, '-map', '0:v', '-map', '1:a', '-c:v', 'copy',
        *COLOR, *common, paths[0])
    for codec in ([CPU] if software else [NVENC, CPU]):
        options = []
        for name, path in zip(('[wide]', '[pip]'), paths[1:]):
            options.extend(['-map', name, '-map', '2:a', *codec, '-pix_fmt', 'yuv420p',
                            '-r', '60', '-fps_mode', 'cfr', *COLOR, *common, path])
        try:
            run(*clips, '-t', f'{count/60:.9f}', '-i', SOURCE, '-i', audio,
                '-filter_complex', LAYOUT, *options)
            return ' '.join(codec)
        except subprocess.CalledProcessError:
            if codec == CPU:
                raise
            print('NVENC 编码失败，改用 x264', flush=True)


def sound(path, count, master):
    lines = read_video(path, '-map', '0:a', '-c', 'copy', '-f', 'framecrc').decode().splitlines()
    for tag in ('#codec_id 0: aac', '#sample_rate 0: 48000', '#tb 0: 1/48000', '#channel_layout_name 0: stereo'):
        if tag not in lines:
            raise ValueError((path, lines[:8]))
    packets = [line.split(',') for line in lines if line.startswith('0,')]
    if not packets or int(packets[-1][2])+int(packets[-1][3]) != count*800:
        raise ValueError(f'AAC 尾部时长异常 {path}')
    if sum(line.startswith('#tb') for line in lines) != 1 or any(
            int(packet[2]) != (index-1)*1024 for index, packet in enumerate(packets)):
        raise ValueError(f'AAC 时间戳异常 {path}')
    result = np.frombuffer(read_video(path, '-map', '0:a', '-f', 'f32le'), '<f4').reshape(-1, 2)
    if not len(master) == count*800 <= len(result) < len(master)+1024:
        raise ValueError((len(master), len(result)))
    correlations = []
    for start in range(0, len(master), 480000):
        source = master[start:start+480000]
        decoded = result[start:start+len(source)]
        for first, second in zip(source.T, decoded.T):
            score = (float(np.corrcoef(first, second)[0, 1]) if first.std() > .0001
                     else float(np.max(np.abs(first-second)) < .005))
            if not np.isfinite(score) or score < .95:
                raise ValueError((path, start, score))
            correlations.append(score)
    return dict(samples=len(result), correlations=correlations,
                pcm_sha256=hashlib.sha256(result).hexdigest())


def thumbs(args, count, crop=''):
    data = subprocess.check_output([*FFMPEG, *args, '-map', '0:v:0', '-vf',
                                    crop+'scale=64:36:flags=area,format=gray', '-frames:v', str(count),
                                    '-fps_mode', 'passthrough', '-f', 'rawvideo', '-'])
    return np.frombuffer(data, np.uint8).reshape(count, 36, 64)


def match(expected, actual, name, pip=False):
    errors = []
    for start in range(0, len(expected), 300):
        delta = actual[start:start+300].astype(np.int16)-expected[start:start+300]
        region = np.abs(delta[:, 1:-1, 1:-1])
        if pip:
            visible = np.ones(region.shape[1:], dtype=bool)
            visible[19:, 36:] = False
            region = region[:, visible]
        errors.extend(region.reshape(len(delta), -1).mean(axis=1))
    worst = int(np.argmax(errors))
    if errors[worst] > 3:
        raise ValueError((name, worst, errors[worst]))
    return dict(mean=float(np.mean(errors)), peak=float(errors[worst]), frame0=worst)


def verify(paths, clips, count, report):
    master = np.frombuffer(read_video(MASTER, '-t', str(count/60), '-ar', '48000', '-ac', '2',
                                      '-f', 'f32le'), '<f4').reshape(-1, 2)
    stage = thumbs(clips, count)
    reference = thumbs(['-i', SOURCE], count)
    crops = [('',), ('crop=1920:1080:0:0,', 'crop=1920:1080:1920:0,'),
             ('', 'crop=768:432:1128:624,')]
    videos = report['videos'] = {}
    for index, path in enumerate(paths):
        size = '3840x1080' if index == 1 else SIZE
        check_timing(path, count, 60, size)
        info = subprocess.run(['ffmpeg', '-hide_banner', '-i', path], capture_output=True).stderr.decode(
            'utf8', errors='replace')
        video, = [line for line in info.splitlines() if 'Video:' in line]
        if not all(token in video for token in ('h264', 'yuv420p(tv, bt709, progressive)', '60 fps')):
            raise ValueError(video)
        item = videos[path.name] = dict(stream=video.strip(), audio=sound(path, count, master),
                                       flash_frames0=inspect_video(path, [0, count]))
        for label, expected, crop in zip(('MMD', 'original'), (stage, reference), crops[index]):
            actual = thumbs(['-i', path], count, crop)
            item[label] = match(expected, actual, label, index == 2 and label == 'MMD')
    if len({item['audio']['pcm_sha256'] for item in videos.values()}) != 1:
        raise ValueError('三条音轨不一致')
    if any(item['flash_frames0'] for item in videos.values()):
        raise ValueError('疑似闪帧，请复核日志')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--test', action='store_true')
    parser.add_argument('--verify', action='store_true')
    parser.add_argument('--cpu', action='store_true')
    parser.add_argument('--work-dir', type=Path, default=FINAL)
    parser.add_argument('--manifest', type=Path)
    args = parser.parse_args()
    spans = [(1, 30), (31, 60)] if args.test else SPANS
    if args.manifest:
        if args.test:
            parser.error('Cannot use a server manifest for local test clips')
        spans = sorted(tuple(map(int, line.split()[1:3]))
                       for line in args.manifest.read_text('utf-8-sig').splitlines() if line.strip())
        expected = 1
        for start, end in spans:
            if start != expected or end < start:
                raise ValueError(f'Invalid segment {start}–{end}, expected {expected}')
            expected = end+1
        if expected != COUNT+1:
            raise ValueError(f'Expected {COUNT} frames, received {expected-1}')
    count = spans[-1][1]
    output = args.work_dir/('后期测试' if args.test else '交付')
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as directory:
        work = Path(directory)
        if args.test:
            rehearsal(work, spans)
        clips, summary = inputs(work if args.test else args.work_dir/'渲染', spans, work)
        paths = [(output if args.verify else work)/name for name in NAMES]
        report = dict(frames=count, fps=60, actor_frames=count*3, mesh=summary, source=str(SOURCE),
                      master=str(MASTER), test=args.test, segments=spans, audio_samples=count*800)
        try:
            if not args.verify:
                report['encoder'] = encode(clips, paths, count, work, args.cpu)
            verify(paths, clips, count, report)
        except Exception as error:
            report['error'] = str(error)
            (output/'最近失败.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), 'utf8')
            raise
        if not args.verify:
            for path in paths:
                path.replace(output/path.name)
        (work/'全曲网格.csv').replace(output/'全曲网格.csv')
        log = output/('独立复验.json' if args.verify else '合成验收.json')
        log.write_text(json.dumps(report, ensure_ascii=False, indent=2), 'utf8')
        (output/'最近失败.json').unlink(missing_ok=True)
        lines = ['# '+('后期短测' if args.test else '合成验收'), '',
                 f'每份 {count} 帧，60 fps，三人网格共 {count*3} 行。网格计数见合成验收.json。',
                 '已逐帧核对时间戳、全画面闪帧、布局与同帧缩略图，三份 AAC 解码一致。',
                 '小窗 768×432，位于 (1128, 624)，覆盖全屏主画面的 16%。主画面比对排除小窗及边框区域。',
                 '本记录不包含局部背景闪烁、动作质量及人工审片结论。', '']
        for name, item in report['videos'].items():
            lines.append(f"- {name}　最低音频相关系数 {min(item['audio']['correlations']):.5f}")
        (output/'验收记录.md').write_text('\n'.join(lines)+'\n', 'utf8')
        print(output, report.get('encoder', '复验通过'))


if __name__ == '__main__':
    main()
