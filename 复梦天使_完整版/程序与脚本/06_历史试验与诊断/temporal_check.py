import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from scipy.spatial.transform import Rotation


ROOT = Path(__file__).resolve().parents[1]/'制作'


def motion(folder):
    rig = json.loads((ROOT/'动作'/'dance_rig.json').read_text(encoding='utf8'))
    report = {}
    with np.load(folder/'dance_motion.npz') as clips:
        for actor,model in rig.items():
            bones = {name:np.asarray(rest) for name,rest in model['bones'].items()}
            root = clips[actor+'/root/p'].astype(float)
            chains = [['上半身','上半身1','上半身2','首','頭']]
            for side in ('.L','.R'):
                chains.append(chains[0][:3]+[name+side for name in ('肩','腕','ひじ','手捩','手首','中指１')])
                chains.append(['下半身']+[name+side for name in ('足','ひざ','足首','つま先')])
            for chain in chains:
                position = root+bones[chain[0]][:3,3]
                world = np.eye(3)
                for index,bone in enumerate(chain):
                    if index:
                        position = position+world@(bones[bone][:3,3]-bones[chain[index-1]][:3,3])
                    key = actor+'/'+bone
                    delta = np.linalg.norm(np.diff(position,n=2,axis=0),axis=1)*1000
                    metrics = {'peak_mm':round(float(delta.max()),3),'at_s':round((int(delta.argmax())+1)/30,3),
                               'p99_mm':round(float(np.percentile(delta,99)),3)}
                    if key+'/q' in clips:
                        rotations = Rotation.from_quat(clips[key+'/q'][:,[1,2,3,0]])
                        basis = bones[bone][:3,:3]
                        world = world@basis@rotations.as_matrix()@basis.T
                        velocity = (rotations[:-1].inv()*rotations[1:]).as_rotvec()
                        change = np.degrees(np.linalg.norm(np.diff(velocity,axis=0),axis=1))
                        metrics.update(peak_deg=round(float(change.max()),3),peak_s=round((int(change.argmax())+1)/30,3))
                    report[key] = metrics
    for field in ('peak_mm','peak_deg'):
        suffix = 'peak_s' if field=='peak_deg' else 'at_s'
        print(field,sorted([(values.get(field,0),name,values[suffix]) for name,values in report.items() if suffix in values],reverse=True)[:6],flush=True)
    return report


def video(path):
    command = ['ffmpeg','-v','error','-xerror','-i',str(path),'-vf','scale=192:108:flags=area,format=gray','-an','-fps_mode','passthrough','-f','rawvideo','-']
    pixels = np.frombuffer(subprocess.check_output(command),np.uint8).reshape(-1,108,192)
    assert len(pixels)==11446
    center = pixels[75:-112]
    avg = center.mean((1,2))
    border = center[:,:,:18].mean((1,2))*.5+center[:,:,-18:].mean((1,2))*.5
    diff = np.abs(np.diff(center.astype(np.int16),axis=0)).mean((1,2))
    output = {}
    transitions = np.arange(77,77+len(diff))
    keep = np.ones(len(diff),dtype=bool)
    if any(label in path.name for label in ('第八版','第九版','第十版','第十一版','第十二版','第十三版')):
        cuts = transitions[diff>8]
        output['cut_candidates'] = cuts.tolist()
        markers = json.loads((ROOT/'动作'/path.stem.split('_')[-1]/'镜头.json').read_text(encoding='utf8'))
        planned = sorted(int(frame) for frame in markers if int(frame)>1)
        keep = ~np.isin(transitions,planned)
        output['unplanned'] = sorted(set(cuts.tolist())-set(planned))
        output['weak_cuts'] = sorted(set(planned)-set(cuts.tolist()))
        output['joins'] = {str(frame):round(float(np.abs(pixels[frame].astype(np.int16)-pixels[frame-1]).mean()),4)
                           for frame in range(600,len(pixels),600)}
        print('切镜候选与分段接缝',output,flush=True)
    if any(label in path.name for label in ('第七版','第八版','第九版','第十版','第十一版','第十二版','第十三版')):
        blocks = center.reshape(len(center),9,12,16,12).mean((2,4))
        changes = np.diff(blocks,axis=0)
        ratio = np.maximum((changes>6).mean((1,2)),(changes< -6).mean((1,2)))
        indices = np.argsort(np.where(keep,ratio,-1))[-8:][::-1]
        output['same_direction_area'] = [[int(index+77),round(float(ratio[index]),4)] for index in indices]
        if '第七版' in path.name:
            output['joins'] = {str(frame):round(float(diff[frame-76]),4) for frame in range(1500,11446,1500)}
        print('同步明暗变化与接缝',output,flush=True)
    for name,series in [('brightness',abs(np.diff(avg))),('edges',abs(np.diff(border))),('difference',diff),('brightness_reversal',abs(np.diff(avg,n=2)))]:
        valid = keep if len(series)==len(keep) else keep[:-1]&keep[1:]
        peaks = np.argsort(np.where(valid,series,-1))[-8:][::-1]
        output[name] = {'p99':round(float(np.percentile(series[valid],99)),4),'peaks':[[int(index+77),round(float(series[index]),4)] for index in peaks]}
        print(name,output[name],flush=True)
    return output


if __name__=='__main__':
    for version in sys.argv[1:]:
        if version == '--v12':
            version = '第十二版'
        if version == '--v13':
            version = '第十三版'
        folder = ROOT/'动作'/version
        result = {'bones':motion(folder)}
        movie = ROOT/f'复梦天使_成片_60fps_{version}.mp4'
        if movie.is_file():
            result['video'] = video(movie)
        destination = folder if version in ('第六版','第七版','第八版','第九版','第十版','第十一版','第十二版','第十三版') else ROOT/'动作'/'第五版'
        destination.mkdir(exist_ok=True)
        (destination/(version+'连续性.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
