from pathlib import Path
import subprocess


folder = Path(__file__).resolve().parents[1] / '制作' / '动作' / '第十版'
original = Path('D:/CloudMusic/三Z-STUDIO,HOYO-MiX - ReDreaming Angel 复梦天使.mp3')
wave = folder / '复梦天使_中文版.wav'
master = folder / '复梦天使_中文版.m4a'


if __name__ == '__main__':
    folder.mkdir(exist_ok=True, parents=True)
    ffmpeg = ['ffmpeg', '-v', 'error', '-xerror', '-y']
    subprocess.run([*ffmpeg, '-i', str(original), '-map', '0:a:0', '-map_metadata', '-1', '-af',
                    'volume=-10dB', '-ar', '48000', '-ac', '2', '-c:a', 'pcm_s24le', str(wave)], check=True)
    subprocess.run([*ffmpeg, '-i', str(wave), '-c:a', 'aac', '-b:a', '320k', str(master)], check=True)
