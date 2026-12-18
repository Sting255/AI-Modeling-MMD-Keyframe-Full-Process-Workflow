"""Blender -b --python-exit-code 1 -P 制作工具/native_physics.py"""

import argparse
import json
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

import bpy
import numpy as np
from mathutils import Euler

TOOLS = Path(__file__).resolve().parent
WORK = TOOLS.parent / '制作' / '原生60帧' / '全曲'
sys.path.insert(0, str(TOOLS))
sys.dont_write_bytecode = True

import cloth_v3
import cloth_v10
import cloth_v15
import dance_physics as physics


class Motion(physics._Motion):
    """World axes, with all distances expressed in unscaled rig units."""

    def __init__(self, arm, frames):
        super().__init__(arm, frames)
        root = arm.parent
        channels = physics._channels(root)
        scales = physics._sample(channels['scale'], root.scale, frames)
        root_scale = float(scales[0, 0])
        if root_scale <= 0 or not np.allclose(scales, root_scale, atol=1e-6):
            raise ValueError(f'{root.name} requires constant positive uniform scale')
        if not np.allclose(arm.matrix_parent_inverse @ arm.matrix_basis, np.eye(4), atol=1e-6):
            raise ValueError(f'{arm.name} requires direct root parenting and identity local transform')
        parent = np.eye(4)
        if root.parent:
            if root.parent.animation_data or root.parent.parent:
                raise ValueError(f'{root.name} requires a static scale group')
            parent = np.asarray(root.parent.matrix_world @ root.matrix_parent_inverse)
        basis = parent[:3, :3]
        group_scale = np.linalg.norm(basis[:, 0])
        if group_scale <= 0 or not np.allclose(basis, np.eye(3) * group_scale, atol=1e-6):
            raise ValueError(f'{root.name} requires a uniform scale group without rotation')
        self.scale = float(root_scale * group_scale)
        if root.rotation_mode == 'QUATERNION':
            rotation = physics._rotation(physics._sample(
                channels['rotation_quaternion'], root.rotation_quaternion, frames))
        elif root.rotation_mode == 'AXIS_ANGLE':
            raise ValueError(f'Unsupported root rotation on {root.name}')
        else:
            angles = physics._sample(channels['rotation_euler'], root.rotation_euler, frames)
            rotation = np.array([np.asarray(Euler(row, root.rotation_mode).to_matrix()) for row in angles])
        self.cache[None] = rotation, self.cache[None][1] / root_scale + parent[:3, 3] / self.scale


class Hem(cloth_v15.Hem):
    def __init__(self, motion, fps):
        self.coat = 'Ctr_L_SkirtA_01' in motion.arm.data.bones
        self.fitted = 'スカート_0_0' in motion.arm.data.bones
        self.frames = np.arange(len(motion.frames))
        self.delay = fps * (.009 if self.fitted else .024) * .85
        basis = motion.transform('上半身1' if self.coat else '上半身')[0]
        inverse = basis.swapaxes(1, 2)
        velocity = cloth_v10._derivative(motion.point('下半身'), fps)
        acceleration = cloth_v10._derivative(velocity, fps)
        turn = (inverse @ cloth_v10._derivative(basis, fps))[:, 1, 0]
        drift = physics._rotate(inverse, -.025 * acceleration - .095 * velocity)[:, :2]
        flare = (.17 * np.maximum(-velocity[:, 2], 0) +
                 .020 * np.maximum(-acceleration[:, 2], 0) + .032 * abs(turn))
        target = np.column_stack([.26 * np.tanh(drift / .26), .32 * np.tanh(flare / .32),
                                  -.17 * np.tanh(turn / 3.)])
        local = physics._rotate(motion.transform('下半身')[0].swapaxes(1, 2), acceleration)
        target[:, :2] -= .085 * np.tanh(local[:, :2] / 8)
        target[:, 2] += .055 * np.tanh(-local[:, 2] / 9)
        self.wave = cloth_v10._spring(target, fps)


def simulate(scene, arm, mesh, frames, executable):
    motion = Motion(arm, frames)
    names, joints, links, radii, transforms = physics._rig(arm, mesh, motion, fabric=True)
    capsules = physics._capsules(motion, False)
    lift = cloth_v10.tune(names, joints, arm)
    cloth_v15.tune(names, joints)
    fps = scene.render.fps / scene.render.fps_base
    header = np.array([len(frames), len(names), transforms.shape[1], capsules.shape[1], len(links)], '<i4')
    settings = np.array([fps, *(np.asarray(scene.gravity) / motion.scale)])
    arrays = (settings, joints, links, radii, transforms, capsules, lift)
    if not all(np.isfinite(array).all() for array in arrays):
        raise ValueError(f'Invalid solver input for {arm.name}')
    payload = header.tobytes() + b''.join(np.asarray(array, '<f8').tobytes() for array in arrays)
    output = subprocess.run([str(executable), '--v15'], input=payload, capture_output=True, check=True)
    values = np.frombuffer(output.stdout, '<f4').reshape(len(frames), len(names), 4).copy()
    if not np.allclose(np.linalg.norm(values, axis=2), 1., atol=1e-5):
        raise ValueError(f'Invalid solver output for {arm.name}')
    cloth_v3._skirt(arm, frames, names, values, Hem(motion, fps))
    cloth_v10.bow(arm, frames, names, values, fps)
    cloth_v10.finish(names, values, fps)
    return names, values, dict(scale=motion.scale, links=len(links), capsules=capsules.shape[1])


def bake(scene):
    if abs(scene.render.fps / scene.render.fps_base - 60) > 1e-5:
        raise ValueError('Expected native 60 fps')
    arms = [obj for obj in scene.objects if obj.type == 'ARMATURE' and '頭' in obj.data.bones]
    if len(arms) != 3 or any(not physics._bag(arm) for arm in arms):
        raise ValueError('Expected three animated stage rigs')
    frames = np.arange(scene.frame_start, scene.frame_end + 1, dtype='f')
    warmup, tail = 60, 12
    padded = np.pad(frames, (warmup, tail), mode='edge')
    report = dict(fps=60, start=scene.frame_start, end=scene.frame_end, frames=len(frames),
                  solver_pre_roll=30, held_pre_roll=warmup, held_tail=tail, performers={})
    with tempfile.TemporaryDirectory(prefix='native_physics_') as directory:
        executable = physics._compile(Path(directory), local_temp=True)
        for arm in arms:
            start = time.perf_counter()
            mesh = max((obj for obj in scene.objects if obj.type == 'MESH' and obj.find_armature() == arm),
                       key=lambda obj: len(obj.data.vertices))
            names, padded_values, stats = simulate(scene, arm, mesh, padded, executable)
            values = padded_values[warmup:-tail]
            stats.update(bones=dict(Counter(map(physics._kind, names))))
            for order, label in ((1, 'step'), (2, 'second_difference')):
                delta = np.diff(values, n=order, axis=0)
                degrees = np.degrees(2 * np.linalg.norm(delta, axis=2))
                stats[label + '_approx_deg'] = dict(max=float(degrees.max(initial=0)),
                                                    p99=float(np.percentile(degrees, 99)) if degrees.size else 0.)
            stats['keys'] = physics._write(arm, frames, names, values)
            stats['seconds'] = round(time.perf_counter() - start, 3)
            report['performers'][arm.name] = stats
            print('Native physics', arm.name, stats, flush=True)
            del values, padded_values
    scene.frame_set(scene.frame_start)
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--work-dir', type=Path, default=WORK)
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
    stage = args.work_dir.resolve() / 'stage.blend'
    if not stage.is_file():
        raise FileNotFoundError(stage)
    bpy.ops.wm.open_mainfile(filepath=str(stage))
    scene = bpy.context.scene
    if not scene.get('native_60'):
        raise ValueError('Expected a native_60 stage')
    if 'source_frames' in scene:
        source = np.asarray(scene['source_frames'])
        if len(source) != scene.frame_end - scene.frame_start + 1 or np.any(np.diff(source) != 1):
            raise ValueError('Expected continuous source frames, without preview cuts')
    report = bake(scene)
    scene['native_physics_start'] = scene.frame_start
    destination = stage.with_name('physics.blend')
    bpy.context.preferences.filepaths.save_version = 0
    if 'FINISHED' not in bpy.ops.wm.save_as_mainfile(filepath=str(destination), copy=True):
        raise RuntimeError(f'Could not save {destination}')
    destination.with_suffix('.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')


if __name__ == '__main__':
    main()
