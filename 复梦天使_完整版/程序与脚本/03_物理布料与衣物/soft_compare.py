import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from native_review import ROOT, FFMPEG, MASTER, check_timing


def compare(folder):
    baseline = ROOT/'服务器渲染/angel_final_20261217_140144/交付'
    original = next(baseline.glob('01*.mp4'))
    for line in (folder/'SHA256SUMS').read_text().splitlines():
        digest, name = line.split()
        if hashlib.sha256((folder/name).read_bytes()).hexdigest()!=digest:
            raise ValueError(name)
    clips = []
    rows = {}
    starts = [17,29,64,79]
    for seconds in starts:
        for first in range(seconds*60+1,seconds*60+121,20):
            path = folder/f'render/part_{first:04d}_{first+19:04d}.mp4'
            check_timing(path,20,60,'1920x1080')
            clips.append(f"file '{path.relative_to(folder).as_posix()}'\nduration 0.333333333\n")
            with path.with_suffix('.csv').open(encoding='utf-8-sig') as stream:
                batch = list(csv.DictReader(stream))
            if len(batch)!=60:
                raise ValueError(path)
            for row in batch:
                rows[int(row['frame']),row['actor']] = row
    with (baseline/'全曲网格.csv').open(encoding='utf-8-sig') as stream:
        old = {(int(row['frame']),row['actor']):row for row in csv.DictReader(stream)
               if (int(row['frame'])-1)//60 in {*starts,*(start+1 for start in starts)}}
    assert len(rows)==1440 and old.keys()==rows.keys()
    results = {}
    for key in list(next(iter(rows.values())))[2:]:
        aggregate = max if key.endswith('excess') else sum
        results[key] = [aggregate(float(row[key]) for row in dataset.values()) for dataset in (old,rows)]
    print(results,flush=True)
    (folder/'网格对比.json').write_text(json.dumps(results,indent=2))
    playlist = folder/'clips.txt'
    playlist.write_text(''.join(clips))
    inputs = ['-f','concat','-safe','0','-i',playlist]
    for start in starts:
        inputs.extend(['-ss',str(start),'-t','2','-i',original])
    inputs.extend(['-i',MASTER])
    audio = ''.join(f'[5:a]atrim=start={start}:duration=2,asetpts=PTS-STARTPTS,afade=t=in:d=0.012,afade=t=out:st=1.98:d=0.02[a{start}];' for start in starts)
    audio += ''.join(f'[a{start}]' for start in starts)+'concat=n=4:v=0:a=1[sound];'
    layout = ('[1:v][2:v][3:v][4:v]concat=n=4:v=1:a=0,settb=1/60,setpts=N[left];'
              '[0:v]settb=1/60,setpts=N,split[right][new];'
              '[left][right]hstack=shortest=1[wide];[sound]asplit[music][track]')
    outputs = []
    for video,sound,name in [('new','music','物理试算'),('wide','track','左现版_右试算')]:
        outputs.extend(['-map',f'[{video}]','-map',f'[{sound}]','-r','60','-c:v','libx264',
                        '-preset','veryfast','-crf','14','-pix_fmt','yuv420p','-colorspace','bt709',
                        '-color_primaries','bt709','-color_trc','bt709','-c:a','aac','-b:a','256k',
                        '-movflags','+faststart',folder/(name+'.mp4')])
    subprocess.run([*FFMPEG,'-y',*inputs,'-filter_complex',audio+layout,*outputs],check=True)
    for path,width in [(folder/'物理试算.mp4',1920),(folder/'左现版_右试算.mp4',3840)]:
        check_timing(path,480,60,f'{width}x1080')
        subprocess.run([*FFMPEG,'-i',path,'-f','null','-'],check=True)


if __name__=='__main__':
    compare(Path(sys.argv[1]))
