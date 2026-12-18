import csv
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image

from native_review import FFMPEG, inspect_video, check_timing, read_video


def sleeve_sheet(folder):
    sources = [folder.parent/'angel_drape1217'/'物理试算.mp4',folder/'物理试算.mp4']
    frames = [np.frombuffer(read_video(path,'-vf','scale=480:270:flags=area,format=gray',
                                       '-f','rawvideo'),np.uint8).reshape(480,270,480)
              for path in sources]
    difference = abs(frames[0].astype(np.int16)-frames[1])
    blocks = difference.reshape(480,27,10,48,10).mean((2,4))
    sheet = Image.new('RGB',(960,6*136))
    for index,window in enumerate(blocks.reshape(12,40,27,48)):
        offset,row,column = np.unravel_index(window.argmax(),window.shape)
        frame = index*40+offset
        left = min(1680,max(0,column*40-100))
        top = min(944,max(0,row*40-48))
        for side,path in enumerate(sources):
            data = subprocess.check_output([*FFMPEG,'-ss',str(frame/60),'-i',path,'-frames:v','1',
                                            '-vf',f'crop=240:136:{left}:{top}','-pix_fmt','rgb24',
                                            '-f','rawvideo','-'])
            sheet.paste(Image.frombytes('RGB',(240,136),data),((index%2*2+side)*240,index//2*136))
    sheet.save(folder/'袖口检查.jpg',quality=96)


def metrics(folder):
    rows = {}
    for path in (folder/'render').glob('part_*.csv'):
        with path.open(encoding='utf-8-sig') as stream:
            batch = list(csv.DictReader(stream))
        if len(batch)==60:
            for row in batch:
                rows[int(row['frame']),row['actor']] = row
    return rows


def review(folder):
    previous = folder.parent/'angel_soft1217'
    old,new = metrics(previous),metrics(folder)
    assert old.keys()==new.keys() and len(new)==1440
    report = {}
    for key in ('leg','lower','inner','self_pairs','L_arm','R_arm','palms','L_hand','R_hand','sleeves'):
        counts = np.array([[int(source[index][key]) for index in sorted(new)] for source in (old,new)])
        report[key] = dict(total=counts.sum(1).tolist(),frames=(counts.reshape(2,480,3).sum(2)>0).sum(1).tolist(),
                           peak=counts.max(1).tolist())
    source = folder/'左现版_右试算.mp4'
    report['flash'] = inspect_video(folder/'物理试算.mp4',[0,120,240,360,480])
    raw = read_video(source,'-vf','scale=768:216:flags=area,format=gray','-f','rawvideo')
    before,after = np.split(np.frombuffer(raw,np.uint8).reshape(480,216,768).astype(np.int16),2,axis=2)
    residual = abs(np.diff(after-before,axis=0)).mean((1,2))
    indices = np.arange(1,480)
    seams = (indices%20==0)&(indices%120!=0)
    for name,mask in [('seams',seams),('within',indices%20!=0)]:
        report[name] = np.percentile(residual[mask],[50,95,100]).tolist()
    print(report)
    (folder/'两轮试算.json').write_text(json.dumps(report,indent=2))
    layout = ('[0:v]crop=1344:1008:288:36[left];[1:v]crop=1344:1008:288:36[right];'
              '[left][right]hstack,drawbox=x=1343:y=0:w=2:h=ih:t=fill:c=white@0.6,settb=1/30,setpts=N[out]')
    label = '第三轮' if folder.name=='angel_cuff1217' else '第二轮'
    target = folder/f'半速_左第一轮_右{label}.mp4'
    subprocess.run([*FFMPEG,'-y','-i',previous/'物理试算.mp4','-i',folder/'物理试算.mp4',
                    '-filter_complex',layout,'-map','[out]','-an','-r','30','-c:v','libx264',
                    '-preset','veryfast','-crf','14','-movflags','+faststart',target],check=True)
    check_timing(target,480,30,'2688x1008')
    sheet = Image.new('RGB',(896,4*336))
    for index,frame in enumerate([74,179,330,445]):
        data = subprocess.check_output([*FFMPEG,'-ss',str(frame/30),'-i',target,'-frames:v','1',
                                        '-vf','scale=896:336','-pix_fmt','rgb24','-f','rawvideo','-'])
        sheet.paste(Image.frombytes('RGB',(896,336),data),(0,index*336))
    sheet.save(folder/'抽帧.jpg',quality=95)


if __name__=='__main__':
    review(Path(sys.argv[1]))
