from itertools import groupby
from pathlib import Path
import json
import sys

import bpy
import numpy as np


OUT = Path(__file__).resolve().parents[1] / '制作' / '动作'
if '--v17' in sys.argv:
    OUT = OUT / '第十七版'
elif '--v16' in sys.argv:
    OUT = OUT / '第十六版'
elif '--v15' in sys.argv:
    OUT = OUT / '第十五版'
elif '--v14' in sys.argv:
    OUT = OUT / '第十四版'
elif '--v13' in sys.argv:
    OUT = OUT / '第十三版'
elif '--v12' in sys.argv:
    OUT = OUT / '第十二版'
elif '--v11' in sys.argv:
    OUT = OUT / '第十一版'
elif '--v10' in sys.argv:
    OUT = OUT / '第十版'
elif '--v9' in sys.argv:
    OUT = OUT / '第九版'
elif '--v8' in sys.argv:
    OUT = OUT / '第八版'
elif '--v7' in sys.argv:
    OUT = OUT / '第七版'
elif '--v6' in sys.argv:
    OUT = OUT / '第六版'
elif '--v5' in sys.argv:
    OUT = OUT / '第五版'
elif '--v4' in sys.argv:
    OUT = OUT / '第四版'
elif '--v3' in sys.argv:
    OUT = OUT / '第三版'
elif '--v2' in sys.argv:
    OUT = OUT / '第二版'
CAST = ('艾尔妲', '德蕾琪娜', '林德薇恩')
COUNT = 5723


def rigs(scene):
    return [scene.objects[name + '皮肤_arm'] for name in CAST]


def measure(scene):
    result = {}
    for arm in rigs(scene):
        mesh = scene.objects[arm.name.removesuffix('_arm') + '_mesh']
        vertices = np.empty(len(mesh.data.vertices) * 3, dtype='f')
        mesh.data.vertices.foreach_get('co', vertices)
        vertices = vertices.reshape(-1, 3)
        bones = {bone.name: np.asarray(bone.matrix_local).tolist() for bone in arm.data.bones
                 if not bone.name.startswith(('_', 'Ctr'))}
        shoe = vertices[(vertices[:, 0] > .025) & (vertices[:, 2] < .085)]
        profile = []
        for bucket, group in groupby(sorted(shoe.tolist(), key=lambda point: point[1]),
                                     key=lambda point: round(point[1] * 200)):
            profile.append(min(group, key=lambda point: point[2]))
        print(arm.name, np.round(np.min(shoe, axis=0), 3), np.round(np.max(shoe, axis=0), 3))
        result[arm.name] = dict(bones=bones, sole=profile)
    (OUT / 'dance_rig.json').write_text(json.dumps(result, ensure_ascii=False), encoding='utf8')


def curves(action, owner, channels):
    slot = action.slots.new(owner.id_type, owner.name)
    strip = action.layers.new('复梦天使').strips.new(type='KEYFRAME')
    bag = strip.channelbag(slot, ensure=True)
    owner.animation_data_create().action = action
    owner.animation_data.action_slot = slot
    coordinates = np.empty((COUNT, 2), dtype='f')
    coordinates[:, 0] = np.arange(1, COUNT + 1)
    linear = bpy.types.Keyframe.bl_rna.properties['interpolation'].enum_items['LINEAR'].value
    modes = np.full(COUNT, linear, dtype='i')
    for group, path, values in channels:
        for axis, column in enumerate(values.T):
            curve = bag.fcurves.new(path, index=axis, group_name=group)
            curve.keyframe_points.add(COUNT)
            coordinates[:, 1] = column
            curve.keyframe_points.foreach_set('co', coordinates.ravel())
            curve.keyframe_points.foreach_set('interpolation', modes)
            curve.update()


def apply(scene):
    arms = rigs(scene)
    with np.load(OUT / 'dance_motion.npz') as archive:
        data = {key: archive[key] for key in archive.files}
    for arm in arms:
        for key, values in data.items():
            if key.startswith(arm.name + '/'):
                bone = key.split('/')[1]
                if bone != 'root' and bone not in arm.pose.bones:
                    raise KeyError(key)
                if values.shape != (COUNT, 4 if key.endswith('/q') else 3) or not np.isfinite(values).all():
                    raise ValueError(key)
        if arm.name + '/root/p' not in data:
            raise KeyError(arm.name)
    for arm in arms:
        root = arm.parent
        root.rotation_euler.z = 0
        channels = []
        for side in ('.L', '.R'):
            for part in ('ひざ', '足首'):
                for constraint in arm.pose.bones[part + side].constraints:
                    if constraint.type in ('IK', 'LIMIT_ROTATION'):
                        constraint.mute = True
        for key, values in data.items():
            if not key.startswith(arm.name + '/'):
                continue
            _, bone, kind = key.split('/')
            if bone == 'root':
                continue
            pose = arm.pose.bones[bone]
            pose.rotation_mode = 'QUATERNION'
            path = pose.path_from_id('rotation_quaternion' if kind == 'q' else 'location')
            channels.append((bone, path, values))
        for owner, tracks in ((root, [('走位', 'location', data[arm.name + '/root/p'])]), (arm, channels)):
            old = owner.animation_data and owner.animation_data.action
            action = bpy.data.actions.new('复梦天使 · ' + owner.name)
            curves(action, owner, tracks)
            if old and old.users == 0 and old.name.startswith('复梦天使 · '):
                bpy.data.actions.remove(old)
        print('dance', arm.name, len(channels), COUNT, flush=True)
    scene.frame_start, scene.frame_end = 1, COUNT
    scene.render.fps, scene.render.fps_base = 30, 1
    scene.frame_set(scene.frame_current)
    return arms


if __name__ == '__main__':
    if '--measure' in sys.argv:
        measure(bpy.context.scene)
    else:
        apply(bpy.context.scene)
