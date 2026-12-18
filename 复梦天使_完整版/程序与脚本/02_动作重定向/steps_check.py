import json
import sys
import numpy as np
from verify_reference import BASE, DEST, joints, blur, norm
from verify_v3 import CONTACT, evaluate


def footwork(versions, rigs, poses):
    with np.load(BASE/'原片多源动捕'/'observations60.npz') as sources:
        reference = sources['xy'][:, :, 10:12, 0]
    report = {}
    for actor, (name, rig) in enumerate(rigs.items()):
        heights = []
        for version in versions:
            with np.load(BASE/version/'dance_motion.npz') as data:
                heights.append(evaluate(data, name, rig, True)[0])
        for first in (88.2, 174.5):
            section = slice(round(first*60), round(first*60)+60)
            target = reference[section, actor]
            tracks = [target]+[pose[section, actor, 15:17, 0] for pose in poses]
            valid = np.isfinite(target)
            ranges = []
            errors = []
            for track in tracks:
                ranges.append([round(float(np.ptp(coords[mask])), 2) if mask.any() else None
                               for coords, mask in zip(track.T, valid.T)])
                if track is not target:
                    errors.append(round(float(np.mean(abs(track-target)[valid])), 2) if valid.any() else None)
            airborne = [np.flatnonzero(height[section].min(1)>CONTACT)+section.start+1 for height in heights]
            report[f'{name} {first}'] = dict(valid_frames=valid.sum(0).tolist(), range_px=ranges,
                                             mean_abs_x_px=errors, both_clear_blender=[group.tolist() for group in airborne])
            print(name,first,ranges,errors,[len(group) for group in airborne])
    return report


def measure():
    rigs = json.loads((BASE/'dance_rig.json').read_text('utf8'))
    captures = np.load(DEST/'rtmpose60.npy')
    hidden = np.repeat(np.load(BASE/'dance_tracks.npz')['interpolated'].T,6,axis=0)[:len(captures)]
    valid = (captures[...,2]>.55)&~hidden[:,:,None]
    versions = ('第十三版','第十四版') if '--v14' in sys.argv else ('第十二版','第十三版')
    if '--v15' in sys.argv:
        versions = ('第十四版','第十五版')
    if '--v16' in sys.argv:
        versions = ('第十五版','第十六版')
    if '--v17' in sys.argv:
        versions = ('第十六版','第十七版')
    points = [captures[...,:2]]+[joints(version,rigs) for version in versions]
    smoothed = [blur(track,1.6) for track in points]
    speeds = [norm(track[6:]-track[:-6]) for track in smoothed]
    report = {}
    for name,first,last,actor,joints_used in [
        ('肘',0,191,slice(None),slice(7,9)),('腕',0,191,slice(None),slice(9,11)),
        ('膝',0,191,slice(None),slice(13,15)),('踝',0,191,slice(None),slice(15,17)),
        ('侧踢',43,44.5,0,16),('踢腿一',50.5,52.2,1,16),('并步一',58.5,59.4,1,16),
        ('踢腿二',62.8,64.5,1,16),('并步二',71.5,72.4,1,15),
        ('踢腿三',149.1,150.8,1,16),('并步三',157.1,158,1,16)]:
        selection = (slice(round(first*60),round(last*60)),actor,joints_used)
        mask = (valid[6:]&valid[:-6])[selection]
        distance = [float(track[selection][mask].sum()) for track in speeds]
        travel = [round(100*value/distance[0],1) for value in distance[1:]]
        error = [round(float(np.median(norm(track[selection]-points[0][selection])[valid[selection]])),2) for track in points[1:]]
        report[name] = dict(seconds=[first,last],travel_percent=travel,median_px=error)
        print(name,travel,error)
    if any(flag in sys.argv for flag in ('--v14', '--v15', '--v16', '--v17')):
        report['说明'] = f'行程和误差依次为{versions[0]}、{versions[1]}。横跳按60帧每秒统计一秒，range_px依次为融合观测、{versions[0]}、{versions[1]}的左右踝横向极差。双脚离地采用项目鞋底接触阈值，帧号从1起算。'
        report['横跳'] = footwork(versions, rigs, points[1:])
    (BASE/versions[-1]/'动作行程.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')


if __name__=='__main__':
    measure()
