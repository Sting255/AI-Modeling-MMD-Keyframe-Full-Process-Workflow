import json
import sys
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from dance_v6 import DEST,SCALE,project,norm,unit
from verify_v3 import BASE,interpolate,measure
from dance_track import blur

VERSION = next((label for flag,label in [('--v11','第十一版'),('--v10','第十版'),('--v9','第九版'),('--v8','第八版'),('--v7','第七版')] if flag in sys.argv),'第六版')
if '--v17' in sys.argv:
    VERSION = '第十七版'
elif '--v16' in sys.argv:
    VERSION = '第十六版'
elif '--v15' in sys.argv:
    VERSION = '第十五版'
elif '--v14' in sys.argv:
    VERSION = '第十四版'
elif '--v13' in sys.argv:
    VERSION = '第十三版'
elif '--v12' in sys.argv:
    VERSION = '第十二版'


def joints(version,rigs):
    cast = []
    with np.load(BASE/version/'dance_motion.npz') as data:
        for index,(name,rig) in enumerate(rigs.items()):
            bones = {key:np.array(value) for key,value in rig['bones'].items()}
            root = interpolate(data[name+'/root/p'],True)
            points = np.zeros((len(root),17,3))
            for side,suffix in enumerate(('.L','.R')):
                arms = ['上半身','上半身1','上半身2']+[bone+suffix for bone in ('肩','腕','ひじ','手捩','手首')]
                legs = ['下半身']+[bone+suffix for bone in ('足','ひざ','足首')]
                for chain,indices in [(arms,{4:5,5:7,7:9}),(legs,{1:11,2:13,3:15})]:
                    position = root+bones[chain[0]][:3,3]
                    world = np.eye(3)
                    for step,bone in enumerate(chain):
                        if step:
                            position = position+world@(bones[bone][:3,3]-bones[chain[step-1]][:3,3])
                        if step in indices:
                            points[:,indices[step]+side] = position
                        basis = bones[bone][:3,:3]
                        quats = interpolate(data[name+'/'+bone+'/q'],True)
                        world = world@basis@Rotation.from_quat(quats[:,[1,2,3,0]]).as_matrix()@basis.T
            cast.append(points)
    if version in ('第六版','第七版','第八版','第九版','第十版','第十一版','第十二版','第十三版','第十四版','第十五版','第十六版','第十七版'):
        return project(np.stack(cast,1)*SCALE[None,:,None,None])
    relative = (np.stack(cast,1)-[0,-7.15,1.32])@Rotation.from_euler('x',-np.pi/2-np.arctan(.28/7.35)).as_matrix()
    return relative[...,:2]* (1920*50/36) / relative[...,2:]+[960,540]


def compare(version,rigs):
    points = joints(version,rigs)
    rtm = np.load(DEST/'rtmpose60.npy')
    reference = rtm[:,:,:,:2]
    hidden = np.repeat(np.load(BASE/'dance_tracks.npz')['interpolated'].T,6,axis=0)[:len(points)]
    valid = (rtm[:,:,:,2]>.55)&~hidden[:,:,None]
    stats = {}
    if version in ('第七版','第八版','第九版','第十版','第十一版','第十二版','第十三版','第十四版','第十五版','第十六版','第十七版'):
        for start,label in [(5,'肩部起伏'),(9,'腕部起伏')]:
            group = slice(start,start+2)
            accepted = valid[:,:,group]
            signals = []
            for trajectory in (reference,points):
                vertical = trajectory[:,:,group,1]
                signals.append((blur(vertical,3)-blur(vertical,11))[accepted])
            stats[label] = dict(original_px=round(float(signals[0].std()),3),
                                model_px=round(float(signals[1].std()),3),
                                correlation=round(float(np.corrcoef(*signals)[0,1]),4))
            print(version,label,stats[label])
    for index,name in enumerate(('肩','肘','腕','髋','膝','踝')):
        group = slice(5+2*index,7+2*index)
        mask = valid[:,:,group]
        delta = points[:,:,group]-reference[:,:,group]
        error = norm(delta)
        stats[name] = dict(px=np.percentile(error[mask],[50,90,99]).round(2).tolist(),offset=np.median(delta[mask],0).round(2).tolist())
        if index%3:
            parent = slice(3+2*index,5+2*index)
            modeled = points[:,:,group]-points[:,:,parent]
            original = reference[:,:,group]-reference[:,:,parent]
            angle = np.degrees(np.arccos((unit(modeled)*unit(original)).sum(-1).clip(-1,1)))
            stats[name]['degrees'] = np.percentile(angle[mask&valid[:,:,parent]&(norm(original)>40)],[50,90,99]).round(2).tolist()
        print(version,name,stats[name])
        if index in [2,5]:
            scores = np.where(mask,error,0).max((1,2))
            worst = np.argsort(scores[:11400].reshape(-1,60).mean(1))[-10:]
            print('worst seconds',worst)
    return stats


def sheet(samples,number):
    sys.path.insert(0,str(BASE.parents[1]/'pose'/'rtm_lib'))
    import cv2
    video = cv2.VideoCapture(str(next((BASE.parents[1]/'动作参考').glob('*35683241822.mp4'))))
    folder = BASE.parent/('渲染检查_'+VERSION)
    rows = []
    for frame in samples:
        video.set(cv2.CAP_PROP_POS_FRAMES,frame-1)
        success,image = video.read()
        assert success
        other = cv2.imdecode(np.fromfile(folder/f'检查_{frame:04d}.png',np.uint8),1)
        row = np.hstack([cv2.resize(pic,(800,450),interpolation=cv2.INTER_AREA)[54:405,94:706] for pic in (image,other)])
        cv2.putText(row,str(frame),(6,22),0,.6,(0,255,255),2)
        rows.append(row)
    video.release()
    cv2.imencode('.jpg',np.vstack(rows))[1].tofile(folder/f'同帧{number}.jpg')


if __name__=='__main__':
    if '--sheet' in sys.argv:
        frames = [int(item) for item in sys.argv if item.isdigit()]
        for start in range(0,len(frames),5):
            sheet(frames[start:start+5],frames[start])
    else:
        rigs = json.loads((BASE/'dance_rig.json').read_text('utf8'))
        previous = {'第十版':'第九版','第九版':'第八版','第八版':'第七版','第七版':'第六版','第六版':'第五版'}
        previous['第十一版'] = '第十版'
        previous['第十二版'] = '第十一版'
        previous['第十三版'] = '第十二版'
        previous['第十四版'] = '第十三版'
        previous['第十五版'] = '第十四版'
        previous['第十六版'] = '第十五版'
        previous['第十七版'] = '第十六版'
        report = {version:compare(version,rigs) for version in (previous[VERSION],VERSION)}
        report['接地'] = measure(VERSION,rigs)
        print(report['接地']['全曲'],report['接地']['四段合计'])
        (BASE/VERSION/'同帧误差.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
