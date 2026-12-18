"""Motion-driven secondary animation for the tenth concert bake."""

from pathlib import Path

import numpy as np

import dance_physics as physics


CHECK = Path(__file__).resolve().parents[1] / '制作' / '渲染检查_第十版' / '物理测试'


def tune(names, joints, arm):
    depths = []
    lift = np.zeros((len(names), 3))
    head = np.asarray(arm.data.bones['頭'].head_local)
    long_hair = 'スカート_0_0' in arm.data.bones
    for index, (name, joint) in enumerate(zip(names, joints)):
        parent = int(joint[0])
        depth = 0 if parent < 0 else depths[parent] + 1
        depths.append(depth)
        kind = physics._kind(name)
        length = np.linalg.norm(joint[5:8] - joint[2:5])
        if kind == 'soft':
            joint[12:16] = 760, 31, .39, .08
            joint[17:] = .094, .094
        elif kind == 'trim':
            joint[12:16] = (1320, 38, .17, .05) if 'Shoes' in name else (920, 31, .24, .06)
            joint[17:] = .075, .075
        elif kind == 'fringe':
            joint[12:16] = 530, 23, .38, .19
            joint[17:] = .32, .20
        elif kind == 'pendant':
            joint[12:16] = 360, 17, .54, .36
            joint[17:] = .71, .36
        elif kind == 'tail':
            joint[12:16] = 69 + 90 / (1 + depth), 7, .96, .36
            joint[17:] = 1.14, .40
        elif kind == 'skirt':
            joint[12:16] = 165 + 210 / (1 + depth), 16, .72, .25
        elif kind == 'hair':
            if long_hair:
                joint[12:16] = 132 + 260 / (1 + depth), 15, .74, .34
            else:
                joint[12:16] = 94 + 220 / (1 + depth), 11, .84, .32
            joint[17:] = .94, min(.40, .11 + 2.7 * length)
            radial = joint[5:7] - head[:2]
            lift[index, :2] = radial / max(.065, np.linalg.norm(radial)) * min(.32, length * 5)
    return lift


def _derivative(values, fps):
    if len(values) < 2:
        return np.zeros_like(values)
    result = np.gradient(values, axis=0) * fps
    for iteration in range(max(1, round(4 * (fps / 60)**2))):
        result[1:-1] = (result[:-2] + 2 * result[1:-1] + result[2:]) * .25
    return result


def _spring(target, fps):
    steps = max(1, int(np.ceil(90 / fps)))
    interval = 1 / (fps * steps)
    damping = np.exp(-14 * interval)
    position = np.zeros(target.shape[1])
    speed = np.zeros_like(position)
    output = np.empty_like(target)
    for index, goal in enumerate(target):
        for step in range(steps):
            speed = damping * speed + (goal - position) * (228 * interval)
            position += speed * interval
        output[index] = position
    return output


def bow(arm, frames, names, values, fps):
    motion = physics._Motion(arm, frames)
    head = motion.transform('頭')[0]
    pitch = np.arctan2(head[:, 2, 1], head[:, 2, 2])
    bend = np.clip((pitch - .41) / .64, 0, 1)
    drive = bend**2 * (3 - 2 * bend) * pitch
    tilt = .34 * drive + .66 * _spring(drive[:, None], fps)[:, 0]
    tilt *= np.clip((pitch - .14) / .45, 0, 1)
    for index, name in enumerate(names):
        bone = arm.data.bones[name]
        if not bone.parent or bone.parent.name not in ('頭', '上半身'):
            continue
        if '_Hair_D_' in name:
            sag, spread = (.41, 0) if name.startswith('Ctr_B_') else (.58, .17)
        elif name.startswith(('Ctr_BL_Hair_', 'Ctr_BR_Hair_', 'Ctr_UL_Hair_', 'Ctr_UR_Hair_')):
            sag, spread = .62, .23
        elif '_String_C_' in name:
            sag, spread = .24, .03
        elif '_HairE_' in name:
            sag, spread = .27, .08
        else:
            continue
        axis = np.array([-sag, -spread * np.sign(bone.head_local.x), 0.])
        length = np.linalg.norm(axis)
        local = axis @ np.asarray(bone.matrix_local)[:3, :3] / length
        angle = .5 * length * tilt[:, None]
        scalar, vector = np.cos(angle), np.sin(angle) * local
        track = values[:, index].astype(float)
        values[:, index, :1] = scalar * track[:, :1] - (vector * track[:, 1:]).sum(1, keepdims=True)
        values[:, index, 1:] = scalar * track[:, 1:] + vector * track[:, :1] + np.cross(vector, track[:, 1:])


class Hem:
    def __init__(self, scene, arm, frames):
        fps = scene.render.fps / scene.render.fps_base
        motion = physics._Motion(arm, frames)
        self.coat = 'Ctr_L_SkirtA_01' in arm.data.bones
        self.fitted = 'スカート_0_0' in arm.data.bones
        basis = motion.transform('上半身1' if self.coat else '上半身')[0]
        inverse = basis.swapaxes(1, 2)
        velocity = _derivative(motion.point('下半身'), fps)
        acceleration = _derivative(velocity, fps)
        turn = (inverse @ _derivative(basis, fps))[:, 1, 0]
        drift = physics._rotate(inverse, -.025 * acceleration - .095 * velocity)[:, :2]
        descent = np.maximum(-velocity[:, 2], 0.)
        release = np.maximum(-acceleration[:, 2], 0.)
        flare = .17 * descent + .020 * release + .032 * np.abs(turn)
        target = np.column_stack([.26 * np.tanh(drift / .26), .32 * np.tanh(flare / .32),
                                  -.17 * np.tanh(turn / 3.)])
        self.wave = _spring(target, fps)
        self.frames = np.arange(len(frames))
        self.delay = fps * (.009 if self.fitted else .024)

    def panel(self, rotation, normal, bone, level):
        if self.fitted:
            weight = (0., 0., .05, .10, .15, .17, .17, .15, .12, .07, .02)[level]
        elif self.coat:
            long_panel = 'SkirtA' in bone.name or '_F_' in bone.name
            weight = ((.10, .36, .37, .17) if long_panel else (.29, .47, .24))[level-1]
        else:
            weight = (.20, .48, .32)[level-1]
        wave = self.wave[np.maximum(0, self.frames - round(level * self.delay))]
        tangent = np.array([-normal[1], normal[0]])
        outward = wave[:, 2] + wave[:, :2] @ normal
        sweep = wave[:, 3] + .65 * (wave[:, :2] @ tangent)
        lateral = np.clip(outward, -.045, .39)[:, None] * normal + sweep[:, None] * tangent
        axes = np.column_stack([lateral[:, 1], -lateral[:, 0], np.zeros(len(wave))])
        rotation[:, 1:] += (.5 * weight) * (axes @ np.asarray(bone.matrix_local)[:3, :3])


def finish(names, values, fps):
    for index, name in enumerate(names):
        track = values[:, index]
        passes = {'hair': 6, 'skirt': 7, 'pendant': 8, 'tail': 4}.get(physics._kind(name), 3)
        for iteration in range(round(passes * (fps / 60)**2)):
            track[1:-1] = (track[:-2] + 2 * track[1:-1] + track[2:]) * .25
        track /= np.linalg.norm(track, axis=1, keepdims=True)
    if not np.isfinite(values).all():
        raise ValueError('Non-finite secondary animation')
