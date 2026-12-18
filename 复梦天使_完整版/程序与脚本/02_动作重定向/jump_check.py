import json
import numpy as np
from dance_track import OUT
from dance_v4 import TIME, SIDES
from dance_v6 import SCALE, DEST
from verify_v3 import evaluate
from verify_reference import joints


def assess(version,rigs):
    reference = np.load(DEST/'rtmpose60.npy')[::2]
    points = joints(version,rigs)[::2]
    summary = {}
    with np.load(OUT/version/'dance_motion.npz') as data, np.load(OUT/version/'dance_targets.npz') as tests:
        for actor,(name,rig) in enumerate(rigs.items()):
            scale = SCALE[actor]
            speed = evaluate(data,name,rig,True)[1]*scale
            summary[name] = dict(slide=np.round(np.where(speed>.32)[0]/60,3).tolist())
            print(version,name,summary[name])
            pelvis = tests[name+'/hips'][:,2]*scale
            soles = np.column_stack([tests[name+'/clearance'+side] for side in SIDES])*scale
            for label,center,radius in [('relay',[31.802,31.035,31.497][actor],.14),
                                        ('sync',[101.09,101.07,101.10][actor],.094)]:
                core = np.abs(TIME-center)<radius
                area = np.abs(TIME-center)<.32
                acceleration = np.polyfit(TIME[core]-center,pelvis[core],2)[0]*2
                delta = points[area,actor,:,1]-reference[area,actor,:,1]
                bounce = delta[:,5:7].mean(1)
                report = dict(pelvis_accel=round(float(acceleration),2),
                              shoulder_rmse_px=round(float(np.sqrt(np.mean(bounce**2))),2),
                              ankle_mae_px=round(float(abs(delta[:,15:]).mean()),2),
                              airborne_frames=int((soles[area].min(1)>.013).sum()),
                              height_cm=np.rint(pelvis[area]*100).astype(int).tolist())
                summary[name][label] = report
                print(label,report)
    return summary


if __name__=='__main__':
    rigs = json.loads((OUT/'dance_rig.json').read_text(encoding='utf8'))
    report = {edition:assess(edition,rigs) for edition in ('第十一版','第十二版')}
    (OUT/'第十二版'/'跳跃检查.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
