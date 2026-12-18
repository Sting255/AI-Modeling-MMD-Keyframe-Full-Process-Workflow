from pathlib import Path
import json
import sys

import bpy
import numpy as np

tools = Path(__file__).resolve().parent
sys.path.insert(0,str(tools))
import dance
import dance_physics as physics


def relative_step(track):
    track = track / np.linalg.norm(track,axis=1,keepdims=True)
    before,after = track[:-1],track[1:]
    cosine = (before*after).sum(1,keepdims=True)
    vector = before[:,:1]*after[:,1:]-after[:,:1]*before[:,1:]-np.cross(before[:,1:],after[:,1:])
    length = np.linalg.norm(vector,axis=1,keepdims=True)
    return vector*np.sign(cosine)*np.degrees(2*np.arctan2(length,abs(cosine)))/np.maximum(length,1.e-12)


def peak(values,center):
    start = center-14
    sample = values[start:start+25]
    return {'中心帧':center,'当帧':round(float(sample[12]),4),'区间峰值':round(float(sample.max()),4),
            '峰值帧':int(sample.argmax()+center-12),'全曲峰值':round(float(values.max()),4),
            '全曲峰值帧':int(values.argmax()+2)}


def examine(arm,frames,side,center):
    curves = physics._channels(arm)
    def steps(bone):
        pose = arm.pose.bones[bone]
        channels = curves[pose.path_from_id('rotation_quaternion')]
        assert len(channels)==4
        return relative_step(physics._sample(channels,pose.rotation_quaternion,frames))
    root = arm.parent
    origin = physics._sample(physics._channels(root)['location'],root.location,frames)
    distance = np.linalg.norm(np.diff(origin,n=2,axis=0),axis=1)*1000*root.parent.scale.x
    knee = np.linalg.norm(np.diff(steps('ひざ'+side),axis=0),axis=1)
    skirts = [bone.name for bone in arm.pose.bones if physics._kind(bone.name)=='skirt'
              and bone.path_from_id('rotation_quaternion') in curves]
    change = np.maximum.reduce([np.linalg.norm(steps(name),axis=1) for name in skirts])
    return {'根位移二阶差分_mm':peak(distance,1897),'膝盖旋转步长向量变化_deg'+side:peak(knee,center),
            '裙摆单帧转角_deg':peak(change,7577)}


def main():
    folder = tools.parent/'制作'
    report = {'说明':'按60帧工程读取曲线，中心帧前后各12帧取峰值，裙摆取全部已烘焙裙骨最大值。'}
    for version in ('第八版','第九版'):
        bpy.ops.wm.open_mainfile(filepath=str(folder/f'复梦天使_分镜_60fps_{version}.blend'))
        scene = bpy.context.scene
        assert scene.render.fps==60 and scene.frame_end==11446
        frames = np.arange(1,scene.frame_end+1)
        arms = list(dance.rigs(scene))
        assert len(arms)==3
        report[version] = {arm.name:examine(arm,frames,side,center) for arm,side,center in
                           zip(arms,('.R','.L','.L'),(7957,5811,8049))}
        print(version,report[version],flush=True)
    (folder/'动作'/'第九版'/'关节抽动对照.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')


if __name__=='__main__':
    main()
