import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
folder = Path(__file__).resolve().parent
sys.path.insert(0, str(folder.parents[2] / '制作工具'))
import cloth_v3
import dance_physics as physics

scene = bpy.context.scene
assert scene.get('dance_version') == 9 and scene.render.fps == 60
arms = sorted([obj for obj in scene.objects if obj.type == 'ARMATURE' and obj.name.endswith('皮肤_arm')],
              key=lambda obj: obj.name)
assert len(arms) == 3
scene.frame_start, scene.frame_end = 1740, 2550
frames = np.arange(scene.frame_start, scene.frame_end + 1)


def stats(arm):
    motion = physics._Motion(arm, frames)
    mesh = scene.objects[arm.name[:-4] + '_mesh']
    names, joints, links, radii, transforms = physics._rig(arm, mesh, motion)
    angles = []
    tips = []
    poses = []
    for name, joint in zip(names, joints):
        path = arm.pose.bones[name].path_from_id('rotation_quaternion')
        assert len(motion.curves[path]) == 4
        quat = physics._sample(motion.curves[path], [1, 0, 0, 0], frames)
        quat /= np.linalg.norm(quat, axis=1, keepdims=True)
        angles.append(quat[60:, 1:] * (360 / np.pi))
        parent = int(joint[0])
        rotation, offset = poses[parent] if parent >= 0 else (np.eye(3), np.zeros(3))
        basis = np.asarray(arm.data.bones[name].matrix_local)[:3, :3]
        head = rotation @ joint[2:5] + offset
        rotation = rotation @ basis @ physics._rotation(quat) @ basis.T
        offset = head - rotation @ joint[2:5]
        poses.append((rotation, offset))
        local = rotation @ joint[5:8] + offset
        tips.append(local[60:] * 1000)
    kinds = np.array(list(map(physics._kind, names)))
    result = {}
    for kind in sorted(set(kinds)):
        mask = kinds == kind
        point = np.array(tips)[mask]
        angle = np.array(angles)[mask]
        swing = np.linalg.norm(point - point.mean(axis=1, keepdims=True), axis=2)
        variation = np.linalg.norm(angle - angle.mean(axis=1, keepdims=True), axis=2)
        step = np.linalg.norm(np.diff(angle, axis=1), axis=2)
        change = np.linalg.norm(np.diff(angle, n=2, axis=1), axis=2)
        result[kind] = np.round([np.percentile(swing, 95), np.percentile(variation, 95),
                                 np.percentile(step, 95), step.max(), change.max()], 3).tolist()
    return result


def sample_mesh():
    cast = [type('Performer', (), {'obj': scene.objects[arm.name[:-4] + '_mesh']})() for arm in arms]
    cloth_v3.install(type('Concert', (), {'cast': cast, 'scene': scene}))
    samples = {arm.name: [] for arm in arms}
    for item in cast:
        correction = item._cloth_v3
        triangles = cloth_v3._array(item.obj.data.loop_triangles, 'vertices', 3, 'i')
        item.body = triangles[np.isin(triangles, correction.body).all(axis=1)]
        assert len(item.body) and len(correction.faces)
    for frame in [1800, 1830, 1932, 1999, 2076, 2124, *range(2160, 2191, 3), 2210, 2237, 2304, 2364, 2420, 2508]:
        scene.frame_set(frame)
        graph = bpy.context.evaluated_depsgraph_get()
        for item, arm in zip(cast, arms):
            obj = item.obj.evaluated_get(graph)
            coords = cloth_v3._array(obj.data.vertices, 'co', 3)
            normals = cloth_v3._array(obj.data.vertices, 'normal', 3)
            correction = item._cloth_v3
            before = coords[correction.ids]
            correction.apply(coords, graph, normals)
            assert np.isfinite(coords).all() and np.isfinite(normals).all()
            shifts = np.linalg.norm(coords[correction.ids] - before, axis=1)
            shell = BVHTree.FromPolygons(coords, correction.faces, all_triangles=True)
            body = BVHTree.FromPolygons(coords, item.body, all_triangles=True)
            samples[arm.name].append([frame, round(float(np.percentile(shifts * 1000, 95)), 2), len(shell.overlap(body))])
    return samples


def legacy_test():
    ticks = np.arange(1, 181)
    with tempfile.TemporaryDirectory(dir=folder) as directory:
        executable = physics._compile(Path(directory), local_temp=True)
        for arm in arms:
            names, values = physics._simulate(scene, arm, ticks, executable)
            curves = physics._channels(arm)
            for index, name in enumerate(names):
                if physics._kind(name) == 'skirt':
                    continue
                path = arm.pose.bones[name].path_from_id('rotation_quaternion')
                old = physics._sample(curves[path], [1, 0, 0, 0], ticks)
                assert np.max(np.linalg.norm(values[:-16, index] - old[:-16], axis=1)) < .004, name


def jump_test():
    import cloth_v10
    original = physics._Motion
    phase = np.arange(180) - 60
    height = .12 * np.sin(np.pi * phase.clip(0, 30) / 30) ** 2

    class Jump(original):
        def __init__(self, arm, ticks):
            super().__init__(arm, np.full_like(ticks, 1800))
            self.cache[None][1][:, 2] += height

    result = {}
    with tempfile.TemporaryDirectory(dir=folder) as directory, patch.object(physics, '_Motion', Jump):
        executable = physics._compile(Path(directory), local_temp=True)
        for arm in arms:
            names, values = physics._simulate(scene, arm, phase, executable)
            cloth_v3._skirt(arm, phase, names, values, cloth_v10.Hem(scene, arm, phase))
            cloth_v10.finish(names, values, 60)
            result[arm.name] = {}
            for kind in ('hair', 'skirt', 'soft', 'pendant'):
                selected = [physics._kind(name) == kind for name in names]
                delta = values[:, selected] - values[45, selected]
                swing = np.percentile(np.linalg.norm(delta, axis=2) * (360 / np.pi), 95, axis=1)
                result[arm.name][kind] = [round(float(value), 3) for value in
                                          (swing[60:90].max(), swing[90:120].max(), swing[96], swing[150])]
    return result


legacy_test()
baseline = {arm.name: stats(arm) for arm in arms}
mesh_before = sample_mesh()
scene['dance_version'] = 10
report = cloth_v3.bake(scene, arms)
current = {arm.name: stats(arm) for arm in arms}
mesh_after = sample_mesh()
comparison = {}
for arm in arms:
    print(arm.name)
    comparison[arm.name] = {}
    for kind, old in baseline[arm.name].items():
        new = current[arm.name][kind]
        print(kind, old, new)
        comparison[arm.name][kind] = {'九': old, '十': new}
result = {'输入': '第九版全曲60fps，1740-2550帧，前60帧预热',
          '指标': ['骨端相对锚点去均值摆幅P95_mm', '局部旋转向量近似摆幅P95_度', '帧差P95_度', '帧差最大_度', '二阶差分最大_度'],
          '对照': comparison, '抽查_帧号_衣物修正P95毫米_裙与下身相交三角形对数': {'九': mesh_before, '十': mesh_after}, '写入': report,
          '十版固定姿势12cm跳跃_角偏移P95度_空中峰值_落地半秒内峰值_落地100ms_落地1s': jump_test()}
(folder / '物理对照.json').write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf8')
