"""在舞蹈、走位及表情加载后调用 apply(scene)。仅写本舞台的相机、灯芯、荧光棒和切镜标记。"""
from pathlib import Path
import re

import bpy
import numpy as np
from mathutils import Vector


ROOT = Path(__file__).resolve().parents[1]
PREFIX = '复梦分镜 · '
END = 5723
CAST = ('德蕾琪娜', '艾尔妲', '林德薇恩')
LENSES = dict(A=30, B=50, C=78, D=26, E=55, F=55, G=40)


def schedule():
    text = (ROOT / '制作' / '分镜方案.md').read_text(encoding='utf-8')
    rows = re.findall(r'^\| (\d+)–(\d+) \| [^|]+ \| ([A-G]) ', text, re.M)
    beats = np.load(ROOT / 'pose' / 'beats.npy')
    starts = [1 + round(float(beats[(int(bar)-1)*4])*30) for bar, _, _ in rows]
    if len(starts) != 33 or int(rows[-1][1]) != 123:
        raise ValueError('请检查分镜方案中的 33 镜与节拍数据')
    starts[0] = 1
    return [(int(bar), code, start, stop-1) for (bar, _, code), start, stop in
            zip(rows, starts, starts[1:] + [END+1])]


def animate(owner, frames, channels):
    animation = owner.animation_data_create()
    old = animation.action
    action = bpy.data.actions.new(PREFIX + owner.name)
    slot = action.slots.new(owner.id_type, owner.name)
    bag = action.layers.new('分镜').strips.new(type='KEYFRAME').channelbag(slot, ensure=True)
    animation.action = action
    animation.action_slot = slot
    if old and old.users == 0 and old.name.startswith(PREFIX):
        bpy.data.actions.remove(old)
    linear = bpy.types.Keyframe.bl_rna.properties['interpolation'].enum_items['LINEAR'].value
    for path, axis, values in channels:
        curve = bag.fcurves.new(path, index=axis)
        keys = curve.keyframe_points
        keys.add(len(frames))
        keys.foreach_set('co', np.column_stack((frames, values)).astype('f').ravel())
        keys.foreach_set('interpolation', np.full(len(frames), linear, 'i'))
        curve.update()


def rhythm(scene):
    frames = np.unique(np.r_[np.arange(1, END, 3), END])
    beat = ((frames-1)/30 - 1/15.6)*2.6
    power = np.interp(beat, [0,32,96,100,112,120,280,288,320,324,336,340,474,480,496],
                      [.38,.76,.76,.44,.44,.72,.75,1,1,.48,.48,1,1,.38,.14])
    for obj in scene.objects:
        if obj.name.startswith('荧光棒'):
            lateral, depth, height = obj.location
            phase = lateral*.49 + depth*.75 + height*2
            swing = (.14+.31*power)*np.sin(beat*np.pi/2 + phase) + .08*np.sin(beat*np.pi + lateral)
            animate(obj, frames, [('rotation_euler', 1, swing)])
        elif obj.name.startswith('灯芯'):
            lateral, _, height = obj.location
            pulse = (.5+.5*np.cos(2*np.pi*beat - abs(lateral)*.48 - height))**3
            rise = np.clip((beat - abs(lateral)*2 - height)/3, 0, 1)
            scale = .36 + rise*(.47 + .33*power*pulse)
            animate(obj, frames, [('scale', axis, scale) for axis in (0, 2)])


def sample(scene, arms):
    names = ['頭', '上半身2', '下半身'] + [part+side for side in ('.L','.R')
                                       for part in ('手首','中指１','ひじ','ひざ','足首','つま先')]
    bones = [[arm.pose.bones[name] for name in names] for arm in arms]
    frames = np.unique(np.r_[np.arange(1, END, 10), 3496, END])
    points = []
    for frame in frames:
        scene.frame_set(int(frame))
        points.append([[tuple(arm.matrix_world @ bone.head) for bone in group]
                       for arm, group in zip(arms, bones)])
    return frames, np.asarray(points)


def smooth(values, radius):
    weights = np.hanning(radius*2+3)[1:-1]
    padded = np.pad(values, ((radius,radius),(0,0)), mode='edge')
    return np.stack([np.convolve(column, weights/weights.sum(), mode='valid') for column in padded.T], axis=1)


def best_angle(points, preferred, portrait):
    heads = points[:,:,0,:2]
    centers = .65*heads + .35*points[:,:,1,:2]
    options = np.linspace(-.52,.52,53)
    projected = centers @ np.array([np.cos(options),np.sin(options)])
    gaps = abs(projected[:,0:1] - projected[:,1:])
    if not portrait:
        gaps = np.concatenate((gaps, abs(projected[:,1:2]-projected[:,2:3])), axis=1)
    penalty = np.maximum(.59-gaps,0)**2
    cost = penalty.mean((0,1))*4 + penalty.max((0,1))*.35 + .36*(options-preferred)**2
    return options[cost.argmin()]


def camera_path(bar, code, frames, poses):
    progress = (frames-frames[0])/(frames[-1]-frames[0])
    ease = progress**2*(3-2*progress)
    sweep = 2*ease-1
    direction = 1 if (bar//4)%2 else -1
    portrait = code == 'C' and bar != 75
    lens = 46 if bar == 75 else LENSES[code]
    if code == 'A':
        travel = {1: -1, 25: 1, 65: -1, 81: .5, 117: 1, 121: 0}[bar]
        depth = -13.55 - travel*sweep*.85 if bar != 121 else -14.4
        target = np.tile([0,.38,2.34], (len(frames),1))
        position = np.tile([0.,0.,2.91], (len(frames),1))
        position[:,1] = depth
        position[:,2] -= .19*(position[:,1]+13.55)
    else:
        preference = dict(B=0,C=0,D=0,E=-.34,F=.34,G=0)[code]
        angle = best_angle(poses, preference, portrait)
        yaw = angle + direction*sweep*.055
        if code == 'G':
            yaw = direction*sweep*(.40 if bar==69 else .31) + angle*.32
        if bar == 17:
            yaw = -.98 + .73*ease
        elif bar == 29:
            yaw = -.07 - .47*np.exp(-((frames-1391)/32.)**2)
        elif bar == 75:
            yaw = -.39 - .25*ease
        elif bar == 77:
            yaw = .18 - .24*ease
        right = np.column_stack((np.cos(yaw),np.sin(yaw),np.zeros(len(yaw))))
        back = np.column_stack((np.sin(yaw),-np.cos(yaw),np.zeros(len(yaw))))
        if portrait:
            target = smooth(poses[:,0,0]*.90 + poses[:,0,1]*.10, 1)
            target[:,2] -= .075
            distance = 3.58 + direction*sweep*.21
            height = target[:,2]+.17
        else:
            target = smooth(poses[:,:,1].mean(1), 3)
            target[:,2] = 1.00
            relative = poses-target[:,None,None,:]
            across = (relative*right[:,None,None,:]).sum(-1)
            near = (relative*back[:,None,None,:]).sum(-1)
            offset = (across.min((1,2))+across.max((1,2)))*.5
            shift = smooth(offset[:,None], 3)*.64
            target += right*shift
            across -= shift[:,None,:]
            half = 18/lens
            vertical = abs(relative[:,:,:,2]) + .135
            vertical[:,:,0] += [.125,.255,.205]
            required = np.maximum((abs(across)+.21)/(half*.88),vertical/(half*.5625*.89)) + near
            reach = required.max((1,2))
            base = max(dict(B=5.85,E=6.52,F=6.52,G=6.45,D=6.65,C=5.65)[code],reach.max())
            distance = base + .18 + direction*sweep*.18
            height = 1.32 + .16*sweep
            if code in 'EFG':
                height = 1.57 + .25*direction*sweep
            if bar == 17:
                height = 2.34 - .82*ease
            if bar == 75:
                height = 1.72 + .26*ease
            if bar in (29,85):
                peak = 1400 if bar==29 else 3994
                height = 1.36 + 2.55*np.exp(-((frames-peak)/47.)**2)
            if code == 'D':
                height = .52+.14*ease
                target[:,2] = .92 + 1.23*ease if bar == 5 else 1.46+.20*direction*sweep
        position = target + back*distance[:,None]
        position[:,2] = height
    rotations = [tuple(Vector(aim-eye).to_track_quat('-Z','Y').to_euler())
                 for eye, aim in zip(position,target)]
    return np.column_stack((frames,position,rotations,np.full(len(frames),lens)))


def fixed(scene):
    camera = next(obj for obj in scene.objects if obj.type=='CAMERA' and obj.name.startswith('镜头 B'))
    camera.animation_data_clear()
    camera.data.animation_data_clear()
    camera.data.lens = 50
    camera.rotation_mode = 'XYZ'
    camera.location = (0,-7.15,1.32)
    camera.rotation_euler = (Vector((0,.2,1.04))-camera.location).to_track_quat('-Z','Y').to_euler()
    for marker in list(scene.timeline_markers):
        if marker.name.startswith(PREFIX) or marker.camera:
            scene.timeline_markers.remove(marker)
    marker = scene.timeline_markers.new(PREFIX+'全曲 B',frame=1)
    marker.camera = camera
    scene.camera = camera
    scene.frame_set(1)
    return [marker]


def apply(scene):
    """读取已求值的舞蹈骨架，烘焙七机位，返回按时间排序的 33 个相机标记。"""
    cameras = {obj.name[3]:obj for obj in scene.objects if obj.type=='CAMERA' and obj.name.startswith('镜头 ')}
    arms = [scene.objects[name+'皮肤_arm'] for name in CAST]
    cuts = schedule()
    ensemble = scene.get('dance_version') == 4
    if ensemble:
        groups = {5:'B',13:'B',21:'B',49:'G',65:'B',69:'E',73:'F',75:'B',113:'E',117:'B',121:'B'}
        cuts = [(bar,groups.get(bar,code),start,stop) for bar,code,start,stop in cuts]
    print('[shots] sampling animated rigs', flush=True)
    times, points = sample(scene, arms)
    paths = {code:[] for code in LENSES}
    for bar, code, start, stop in cuts:
        frames = np.unique(np.r_[np.arange(start,stop,5),stop])
        poses = np.stack([np.interp(frames,times,column) for column in points.reshape(len(times),-1).T],
                         axis=1).reshape(len(frames),*points.shape[1:])
        path = camera_path(bar, code, frames, poses)
        if ensemble and bar in (5,9,13,21,49,65,73,75,113,117,121):
            phase = (frames-start)/(stop-start)
            focus = smooth(poses[:,:,1].mean(1),4)
            focus[:,2] = 1.0
            if bar in (21,117,121):
                focus[:,2] -= .11*np.clip((frames-(1073 if bar==21 else 5557))/12,0,1)
            angle = (.07 if bar in (21,117,121) else .22)*np.cos(phase*np.pi)
            if bar==121:
                angle = -.07+.07*phase
            radius = np.linalg.norm(path[:,1:3]-focus[:,:2],axis=1)
            radius = np.clip(radius,5.75,7.35)
            if bar in (21,117,121):
                radius = 6.9-1.25*np.clip((frames-(993 if bar==21 else 5450))/48,0,1)
                if bar==121:
                    radius += 1.85*phase**2
            path[:,1] = focus[:,0]+radius*np.sin(angle)
            path[:,2] = focus[:,1]-radius*np.cos(angle)
            path[:,3] = 1.19+.16*np.cos(phase*np.pi)
            path[:,4:7] = [tuple(Vector(aim-eye).to_track_quat('-Z','Y').to_euler()) for eye,aim in zip(path[:,1:4],focus)]
        paths[code].append(path)
    for code, segments in paths.items():
        camera = cameras[code]
        camera.rotation_mode = 'XYZ'
        camera.data.dof.focus_object = arms[{'E':1,'F':2}.get(code,0)]
        camera.data.dof.focus_subtarget = '頭'
        data = np.vstack(segments)
        animate(camera,data[:,0],[(path, axis, data[:,first+axis])
                                  for path,first in [('location',1),('rotation_euler',4)] for axis in range(3)])
        if code == 'C':
            animate(camera.data,data[:,0],[('lens',0,data[:,7])])
    rhythm(scene)
    for marker in list(scene.timeline_markers):
        if marker.name.startswith(PREFIX):
            scene.timeline_markers.remove(marker)
    markers = []
    for index,(bar, code, start, stop) in enumerate(cuts,1):
        marker = scene.timeline_markers.new(f'{PREFIX}{index:02} {code} | {bar:03}',frame=start)
        marker.camera = cameras[code]
        markers.append(marker)
    scene.camera = cameras['A']
    scene.frame_set(1)
    print('[shots] 33 cuts, 7 cameras, 1–5723',flush=True)
    return markers
