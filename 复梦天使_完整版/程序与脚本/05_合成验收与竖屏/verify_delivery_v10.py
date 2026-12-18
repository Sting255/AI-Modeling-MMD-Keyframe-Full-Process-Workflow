import json
import sys
import subprocess
from fractions import Fraction
from pathlib import Path

import numpy as np
from music_v10 import master, original


root = Path(__file__).resolve().parents[1]
folder = root / '制作'
source = next((root / '动作参考').glob('*35683241822.mp4'))
edition = '第十一版' if '--v11' in sys.argv else '第十版'
if '--v12' in sys.argv:
    edition = '第十二版'
if '--v13' in sys.argv:
    edition = '第十三版'
director = folder / f'复梦天使_成片_60fps_{edition}.mp4'
fixed = folder / f'复梦天使_固定机位_60fps_{edition}.mp4'
comparison = folder / f'原片与{edition}固定机位_全曲同步对照.mp4'
excerpt = folder / f'原片与{edition}_原速对照.mp4'
output = folder / '动作' / edition


def ffmpeg(path, *options):
    return subprocess.check_output(['ffmpeg', '-v', 'error', '-xerror', '-i', str(path), *options, '-'])


def check(path, count, height):
    rows = ffmpeg(path, '-map', '0:v:0', '-c', 'copy', '-f', 'framecrc').decode().splitlines()
    base = Fraction(next(row.split()[-1] for row in rows if row.startswith('#tb')))
    dimensions = next(row.split()[-1] for row in rows if row.startswith('#dimensions'))
    stamps = sorted(int(row.split(',')[2]) for row in rows if row.startswith('0,'))
    error = max(abs(stamp * base - Fraction(index, 60)) for index, stamp in enumerate(stamps))
    if len(stamps) != count or dimensions != f'1920x{height}' or error > (Fraction(1, 2000) if path == source else 0):
        raise ValueError((path, dimensions, len(stamps), error))
    audio = ffmpeg(path, '-map', '0:a:0', '-c', 'copy', '-f', 'hash', '-hash', 'sha256').decode().strip()
    samples = len(ffmpeg(path, '-map', '0:a:0', '-ac', '1', '-ar', '48000', '-f', 's16le')) // 2
    if abs(samples - count * 800) > 2048:
        raise ValueError((path, 'audio length', samples))
    return dict(frames=count, dimensions=dimensions, time_error_ms=round(float(error) * 1000, 4),
                audio_samples=samples, audio_hash=audio)


def gray(path, filters, width):
    data = ffmpeg(path, '-map', '0:v:0', '-vf', filters + ',format=gray', '-fps_mode', 'passthrough', '-f', 'rawvideo')
    return np.frombuffer(data, np.uint8).reshape(-1, 54, width)


def alignment(original, assembled):
    errors = []
    for shift in range(-2, 3):
        delta = original[2:-2].astype(np.int16) - assembled[2+shift:len(original)-2+shift]
        errors.append(round(float(np.abs(delta).mean()), 4))
    if np.argmin(errors) != 2:
        raise ValueError(('frame alignment', errors))
    return errors


def main():
    report = {}
    signature = ffmpeg(master, '-map', '0:a:0', '-c', 'copy', '-f', 'hash', '-hash', 'sha256').decode().strip()
    signals = [np.frombuffer(ffmpeg(path, '-map', '0:a:0', '-ac', '1', '-ar', '12000', '-f', 'f32le'), '<f4')
               for path in (original, master)]
    samples = min(map(len, signals))
    similarity = float(np.corrcoef(*(signal[:samples] for signal in signals))[0, 1])
    if similarity < .98:
        raise ValueError(('Chinese soundtrack', similarity))
    report['中文原曲与转码波形相关性'] = similarity
    for path in (source, director, fixed, comparison, excerpt):
        result = check(path, 3360 if path == excerpt else 11446, 596 if path in (comparison, excerpt) else 1080)
        if path in (director, fixed, comparison) and signature != result['audio_hash']:
            raise ValueError((path, 'soundtrack mismatch'))
        report[path.name] = result
        print(path.name, result, flush=True)
    screen = gray(comparison, 'crop=1920:540:0:56,scale=192:54:flags=area', 192)
    for path, half in ((source, screen[:, :, :96]), (fixed, screen[:, :, 96:])):
        picture = gray(path, 'scale=96:54:flags=area', 96)
        report[path.name]['comparison_mae_shift_minus2_to_2'] = alignment(picture, half)
    assert len(gray(excerpt, 'scale=96:54:flags=area', 96)) == 3360
    motion = gray(director, 'scale=96:54:flags=area', 96)
    assert len(motion) == 11446
    planned = json.loads((output / '镜头.json').read_text(encoding='utf8'))
    assert len(planned) == 60 and '1' in planned
    duplicate = np.all(motion[1:] == motion[:-1], axis=(1, 2))
    report['director_identical_adjacent_frames'] = (np.flatnonzero(duplicate) + 2).tolist()
    print('Repeated frames', int(duplicate.sum()), flush=True)
    (output / '成片核验.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')


if __name__ == '__main__':
    main()
