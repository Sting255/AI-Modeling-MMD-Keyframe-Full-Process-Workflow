import os
import shutil
import subprocess
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

import bpy
import numpy as np


def _compile(directory, local_temp=False):
    tools = Path(os.environ['ProgramFiles(x86)']) / 'Microsoft Visual Studio/2022'
    setup = next(tools.glob('*/VC/Auxiliary/Build/vcvars64.bat'), None)
    if not setup:
        raise RuntimeError('dance_physics requires the Visual Studio 2022 C++ build tools')
    shutil.copyfile(Path(__file__).with_suffix('.cpp'), directory / 'dance_physics.cpp')
    command = f'call "{setup}" >nul && cl /nologo /std:c++17 /O2 /EHsc dance_physics.cpp'
    environment = {**os.environ, 'TMP': str(directory), 'TEMP': str(directory)} if local_temp else None
    process = subprocess.run(command, cwd=directory, shell=True, capture_output=True, env=environment)
    if process.returncode:
        raise RuntimeError((process.stdout + process.stderr).decode('mbcs', errors='replace'))
    return directory / 'dance_physics.exe'


def _bag(owner):
    animation = owner.animation_data
    if animation and animation.action:
        return animation.action.layers[0].strips[0].channelbag(animation.action_slot)


def _channels(owner):
    bag = _bag(owner)
    result = defaultdict(dict)
    if bag:
        for curve in bag.fcurves:
            if not curve.mute:
                result[curve.data_path][curve.array_index] = curve
    return result


def _sample(curves, default, frames):
    values = np.tile(np.asarray(default, dtype=float), (len(frames), 1))
    for axis, curve in curves.items():
        points = curve.keyframe_points
        coords = np.empty((len(points), 2), dtype='f')
        points.foreach_get('co', coords.ravel())
        if not curve.modifiers and len(points) and points[0].interpolation == 'LINEAR':
            values[:, axis] = np.interp(frames, coords[:, 0], coords[:, 1])
        else:
            values[:, axis] = [curve.evaluate(float(frame)) for frame in frames]
    return values


def _rotation(quaternion):
    quaternion = quaternion / np.linalg.norm(quaternion, axis=1, keepdims=True)
    scalar, axis = quaternion[:, :1], quaternion[:, 1:]
    cross = np.cross(axis[:, None, :], np.eye(3))
    return np.eye(3) + 2 * (axis[:, :, None] * axis[:, None, :] -
                           (axis**2).sum(1)[:, None, None] * np.eye(3) - scalar[:, :, None] * cross)


def _rotate(matrix, point):
    return (matrix @ np.asarray(point)[..., None])[..., 0]


class _Motion:
    def __init__(self, arm, frames):
        self.arm = arm
        self.frames = frames
        self.curves = _channels(arm)
        root = arm.parent
        location = _sample(_channels(root)['location'], root.location, frames)
        self.cache = {None: (np.eye(3), location)}

    def transform(self, name):
        if name not in self.cache:
            pose = self.arm.pose.bones[name]
            parent = pose.parent.name if pose.parent else None
            rotation, offset = self.transform(parent)
            rest = np.asarray(pose.bone.matrix_local)
            head, basis = rest[:3, 3], rest[:3, :3]
            position = _rotate(rotation, head) + offset
            locations = self.curves.get(pose.path_from_id('location'))
            if locations:
                position += _rotate(rotation @ basis, _sample(locations, pose.location, self.frames))
            rotations = self.curves.get(pose.path_from_id('rotation_quaternion'))
            if rotations:
                local = _rotation(_sample(rotations, pose.rotation_quaternion, self.frames))
                rotation = rotation @ basis @ local @ basis.T
            self.cache[name] = rotation, position - _rotate(rotation, head)
        return self.cache[name]

    def point(self, name, offset=(0, 0, 0), rest=False):
        point = np.asarray(self.arm.data.bones[name].head_local) + offset
        if rest:
            return point
        rotation, translation = self.transform(name)
        return _rotate(rotation, point) + translation


def _capsules(motion, rest):
    scale = motion.arm.data.bones['頭'].head_local.z / 1.5

    def point(name, offset=(0, 0, 0)):
        return motion.point(name, np.array(offset) * scale, rest)

    pelvis = point('下半身', (0, 0, -.05))
    chest = point('上半身2', (0, .015, .08))
    head = point('頭', (0, -.015, .075))
    shapes = [(pelvis, point('上半身1'), .099), (point('上半身1'), chest, .092),
              (chest, point('首'), .081), (head, head, .104)]
    for side in ('.L', '.R'):
        hip, knee, ankle = [point(part + side) for part in ('足', 'ひざ', '足首')]
        upper, elbow, wrist = [point(part + side) for part in ('腕', 'ひじ', '手首')]
        shapes.extend([(hip, knee, .075), (knee, ankle, .048),
                       (upper, elbow, .041), (elbow, wrist, .033)])
    return np.stack([np.concatenate([start, end, np.full(start.shape[:-1] + (1,), radius * scale)], axis=-1)
                     for start, end, radius in shapes], axis=-2)


def _kind(name):
    if name.startswith(('胸.', '尻上.', '尻下.', '足2.')):
        return 'soft'
    if name.startswith('スカート_') or 'Skirt' in name:
        return 'skirt'
    if not name.startswith(('Ctr_', 'Skn_')) or 'Teeth' in name:
        return None
    if 'String_C_' in name or 'Tail' in name:
        return 'tail'
    if any(tag in name for tag in ('Hairpin', 'HairAcc', 'Antler', 'Cap', 'Collar', 'Clavicle', 'Shoes')):
        return 'trim'
    if 'Hair' in name:
        return 'fringe' if '_F_' in name or '_T_' in name else 'hair'
    if any(tag in name for tag in ('Link', 'Zui', 'Knot', 'String', 'Bell', 'Ear', 'Doll', 'Ribbon')):
        return 'pendant'


def _parameters(kind, length, depth):
    if kind == 'soft':
        return 1400, 42, .30, .12, 0, .105, .105
    if kind == 'trim':
        return 1850, 49, .13, .08, 0, .065, .065
    if kind == 'fringe':
        return 780, 32, .26, .34, .004, .32, .18
    if kind == 'pendant':
        return 520, 23, .48, .62, .006, .73, .39
    if kind == 'tail':
        return 92 + 170 / (depth + 1), 12, .78, .68, .034, 1.12, .34
    if kind == 'skirt':
        return 215 + 285 / (depth + 1), 23, .58, .48, .012, .98, min(.48, .18 + length * 3)
    return 115 + 330 / (depth + 1), 18, .64, .58, .011, .98, min(.40, .095 + length * 2.6)


def _selection(arm, mesh):
    used = {group.group for vertex in mesh.data.vertices for group in vertex.groups if group.weight > .001}
    weighted = {mesh.vertex_groups[index].name for index in used}
    return [bone for bone in arm.data.bones if _kind(bone.name) and
            (bone.name in weighted or bone.name.startswith(('胸.', 'スカート_')))]


def _anchor(name):
    for prefix in ('足首', 'ひざ', '足'):
        if name.startswith(prefix + 'D'):
            return prefix + name[-2:]
    return name


def _rig(arm, mesh, motion, fabric=False):
    bones = _selection(arm, mesh)
    selected = {bone.name for bone in bones}
    children = defaultdict(list)
    parents = {}
    for bone in bones:
        parent = bone.parent
        while parent.name not in selected and parent.name.startswith(('Ctr_', 'Skn_')):
            parent = parent.parent
        parents[bone.name] = parent.name
        children[parent.name].append(bone)

    indices, anchors, depths, rings = {}, {}, {}, defaultdict(list)
    rows, names = [], []

    def insert(bone):
        name = bone.name
        if name in indices:
            return
        parent = parents[name]
        if parent in selected:
            insert(arm.data.bones[parent])
        parent_index = indices.get(parent, -1)
        anchor = rows[parent_index][1] if parent_index >= 0 else anchors.setdefault(_anchor(parent), len(anchors))
        depth = depths[name] = depths.get(parent, -1) + 1
        head = np.array(bone.head_local)
        tip = np.array(bone.tail_local)
        kind = _kind(name)
        following = [child for child in children[name] if _kind(child.name) == kind]
        if following:
            tip = np.array(min(following, key=lambda child: (child.head_local - bone.tail_local).length).head_local)
        elif name.startswith('スカート_10_'):
            tip = head + .55 * (head - np.array(bone.parent.head_local))
        elif kind in ('tail', 'hair', 'skirt', 'pendant'):
            end = bone
            while True:
                segments = [child for child in end.children if '锤' not in child.name and
                            child.name not in selected and '补' not in child.name]
                if len(segments) != 1:
                    break
                end = segments[0]
                if end.name.endswith('_end'):
                    tip = np.array(end.head_local)
                    break
                tip = np.array(end.tail_local)
        length = np.linalg.norm(tip - head)
        if length < .001:
            tip = head + np.array(bone.matrix_local.col[1][:3]) * .025
            length = .025
        index = indices[name] = len(rows)
        if kind == 'skirt' and '_Mot_' not in name:
            rings[depth].append(index)
        rows.append([parent_index, anchor, *head, *tip, *bone.matrix_local.to_quaternion(),
                     *_parameters(kind, length, depth)])
        names.append(name)

    for bone in bones:
        insert(bone)
    joints = np.array(rows, dtype=float)
    tips = joints[:, 5:8]
    links = []
    for ring in rings.values():
        if len(ring) < 3:
            continue
        ring.sort(key=lambda index: np.arctan2(tips[index, 0], -tips[index, 1]))
        for first, second in zip(ring, ring[1:] + ring[:1]):
            distance = np.linalg.norm(tips[first] - tips[second])
            if distance < .235:
                links.append((first, second, distance))
    if fabric:
        pairs = {tuple(sorted((first, second))) for first, second, length in links}
        for first, second, length in links.copy():
            for child, neighbor in ((first, second), (second, first)):
                parent = int(joints[neighbor, 0])
                if parent < 0 or _kind(names[parent]) != 'skirt' or int(joints[child, 0]) == parent:
                    continue
                pair = tuple(sorted((child, parent)))
                diagonal = np.linalg.norm(tips[child]-tips[parent])
                if pair not in pairs and .002 < diagonal < .24:
                    links.append((*pair, diagonal))
                    pairs.add(pair)
    rest = _capsules(motion, True)
    segment = rest[:, 3:6] - rest[:, :3]
    delta = tips[:, None, :] - rest[:, :3]
    along = (delta * segment).sum(2) / np.maximum((segment**2).sum(1), 1.e-9)
    clearance = np.linalg.norm(delta - along.clip(0, 1)[:, :, None] * segment, axis=2)
    radii = np.minimum(clearance * .98, rest[:, 6] + joints[:, 16:17])
    transforms = []
    for anchor in anchors:
        rotation, offset = motion.transform(anchor)
        rotation = np.broadcast_to(rotation, (len(motion.frames), 3, 3))
        transforms.append(np.concatenate([rotation, offset[:, None, :]], axis=1))
    return names, joints, np.array(links, dtype=float), radii, np.stack(transforms, axis=1)


def _simulate(scene, arm, frames, executable):
    motion = _Motion(arm, frames)
    mesh = scene.objects[arm.name.removesuffix('_arm') + '_mesh']
    fabric = scene.get('dance_version') in (15, 16, 17)
    names, joints, links, radii, transforms = _rig(arm, mesh, motion, fabric)
    capsules = _capsules(motion, False)
    fps = scene.render.fps / scene.render.fps_base
    header = np.array([len(frames), len(names), transforms.shape[1], capsules.shape[1], len(links)], dtype='i')
    settings = np.array([fps, *scene.gravity], dtype=float)
    command = [str(executable)]
    arrays = [header, settings, joints, links, radii, transforms, capsules]
    if scene.get('dance_version') in (10,11,12,13,14,15,16,17):
        import cloth_v10
        arrays.append(cloth_v10.tune(names, joints, arm))
        if fabric:
            import cloth_v15
            cloth_v15.tune(names, joints)
        command.append('--v15' if fabric else '--v10')
    payload = b''.join(array.tobytes() for array in arrays)
    result = subprocess.run(command, input=payload, stdout=subprocess.PIPE, check=True)
    values = np.frombuffer(result.stdout, dtype='f').reshape(len(frames), len(names), 4)
    if not np.isfinite(values).all() or not np.allclose(np.linalg.norm(values, axis=2), 1., atol=1.e-5):
        raise ValueError(f'Invalid physics output for {arm.name}')
    filtered = values.copy()
    for iteration in range(max(1, round(6 * (fps / 60)**2))):
        filtered[1:-1] = (filtered[:-2] + 2 * filtered[1:-1] + filtered[2:]) * .25
    filtered /= np.linalg.norm(filtered, axis=2, keepdims=True)
    return names, filtered


def _reduce(values):
    count, bones = values.shape[:2]
    keep = np.ones((count, bones), dtype=bool)
    for stride in (1, 2, 4, 8):
        starts = np.arange(0, count - 2 * stride, 2 * stride)
        middle = starts + stride
        valid = np.ones((len(starts), bones), dtype=bool)
        for offset in range(1, 2 * stride):
            if offset != stride:
                valid &= ~keep[starts + offset]
        error = values[middle] - .5 * (values[starts] + values[starts + 2 * stride])
        keep[middle] = ~valid | ((error**2).sum(2) > .0011**2)
    return keep


def _write(arm, frames, names, values):
    bag = _bag(arm)
    paths = {arm.pose.bones[name].path_from_id(prop) for name in names
             for prop in ('rotation_quaternion', 'rotation_euler')}
    for curve in list(bag.fcurves):
        if curve.data_path in paths:
            bag.fcurves.remove(curve)
    keep = _reduce(values)
    linear = bpy.types.Keyframe.bl_rna.properties['interpolation'].enum_items['LINEAR'].value
    modes = np.full(len(frames), linear, dtype='i')
    for index, name in enumerate(names):
        pose = arm.pose.bones[name]
        pose.rotation_mode = 'QUATERNION'
        path = pose.path_from_id('rotation_quaternion')
        mask = keep[:, index]
        samples = values[mask, index]
        coords = np.empty((len(samples), 2), dtype='f')
        coords[:, 0] = frames[mask]
        for axis in range(4):
            curve = bag.fcurves.new(path, index=axis, group_name='物理 · ' + _kind(name))
            curve.keyframe_points.add(len(samples))
            coords[:, 1] = samples[:, axis]
            curve.keyframe_points.foreach_set('co', coords.ravel())
            curve.keyframe_points.foreach_set('interpolation', modes[:len(samples)])
            curve.update()
    arm.animation_data.action.update_tag()
    arm.update_tag()
    return int(keep.sum() * 4)


def bake(scene, arms):
    frames = np.arange(scene.frame_start, scene.frame_end + 1, dtype='f')
    report = {}
    with tempfile.TemporaryDirectory(prefix='dance_physics_') as directory:
        executable = _compile(Path(directory))
        for arm in arms:
            start = time.perf_counter()
            names, values = _simulate(scene, arm, frames, executable)
            keys = _write(arm, frames, names, values)
            report[arm.name] = dict(Counter(map(_kind, names)), keys=keys)
            print('Physics', arm.name, report[arm.name], round(time.perf_counter() - start, 2), 's', flush=True)
    return report
