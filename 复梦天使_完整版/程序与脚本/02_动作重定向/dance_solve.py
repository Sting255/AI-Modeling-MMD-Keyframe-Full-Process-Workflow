import json
import sys

import numpy as np
from scipy.ndimage import label
from scipy.spatial.transform import Rotation

from dance_track import FRAMES, OUT, blur, median, norm, tracks, unit


def transpose(array):
    return array.swapaxes(-1, -2)


def transform(matrix, vector):
    return (matrix @ np.asarray(vector)[..., None])[..., 0]


def basis(axis, plane):
    primary = unit(axis)
    normal = unit(np.cross(primary, plane))
    return np.stack([primary, np.cross(normal, primary), normal], axis=-1)


def torso(lateral, vertical):
    return basis(vertical, lateral)[..., [1, 2, 0]]


def blend(first, second, amount):
    relative = Rotation.from_matrix(transpose(first) @ second).as_rotvec()
    return first @ Rotation.from_rotvec(relative * np.asarray(amount)[..., None]).as_matrix()


def limit(matrix, maximum):
    vector = Rotation.from_matrix(matrix).as_rotvec()
    return Rotation.from_rotvec(unit(vector) * np.minimum(norm(vector), maximum)[:, None]).as_matrix()


def stable(matrix, sigma=1.35):
    quat = Rotation.from_matrix(matrix).as_quat()
    quat[1:] *= np.cumprod(np.where((quat[:-1] * quat[1:]).sum(1) < 0, -1, 1))[:, None]
    return Rotation.from_quat(blur(quat, sigma)).as_matrix()


def quaternion(matrix):
    result = Rotation.from_matrix(matrix).as_quat()
    result[1:] *= np.cumprod(np.where((result[:-1] * result[1:]).sum(1) < 0, -1, 1))[:, None]
    return result[:, [3, 0, 1, 2]]


def lock_steps(position, clearance):
    speed = norm(np.gradient(blur(position, 1.8), axis=0))
    planted = (clearance < .023) & (speed < .024)
    groups, count = label(planted)
    delta = np.zeros_like(position)
    for group in range(1, count + 1):
        indices = np.flatnonzero(groups == group)
        if len(indices) < 4:
            continue
        held = position[indices]
        anchor = np.median(held, axis=0) if len(held) < 30 else blur(held, 15)
        delta[indices] = np.clip(anchor - held, -.087, .087)
    return position + blur(delta, 1.2), planted


class Retarget:
    def __init__(self, name, rig, body, root):
        self.name = name
        self.pose = body
        self.xy = root.copy()
        self.bones = {key: np.array(value) for key, value in rig['bones'].items()}
        self.sole = np.array(rig['sole'])
        self.results = {}
        self.world = {}
        self.test = {}

    def head(self, bone):
        return self.bones[bone][:3, 3]

    def rotation(self, bone, target, parent=None):
        rest = self.bones[bone][:3, :3]
        relative = target if parent is None else transpose(self.world[parent]) @ target
        self.results[bone + '/q'] = quaternion(rest.T @ relative @ rest)
        self.world[bone] = target

    def spine(self):
        pose = self.pose
        hips = pose[:, 9] - pose[:, 10]
        across = pose[:, 5] - pose[:, 6]
        up = pose[:, 5:7].mean(1)
        vertical = np.array([0., 0., 1.])
        pelvis = stable(basis(hips, np.cross(vertical, hips)), 1.7)
        chest = stable(torso(across, up), 1.25)
        pelvis = blend(pelvis, chest, .19)
        self.rotation('下半身', pelvis)
        self.rotation('上半身', blend(pelvis, chest, .45))
        self.rotation('上半身1', blend(pelvis, chest, .7), '上半身')
        self.rotation('上半身2', chest, '上半身1')
        face = basis(pose[:, 3] - pose[:, 4], pose[:, 3:5].mean(1) - pose[:, 0])
        face = stable(face @ Rotation.from_euler('x', -.065).as_matrix(), 1.9)
        head = chest @ limit(transpose(chest) @ face, 1.25)
        self.rotation('首', blend(chest, head, .39), '上半身2')
        self.rotation('頭', head, '首')

    def arm(self, side):
        pose = self.pose
        suffix = ('.L', '.R')[side]
        sign = (1, -1)[side]
        shoulder, arm, elbow, wrist = [base + suffix for base in ('肩', '腕', 'ひじ', '手首')]
        hand = (62, 41)[side]
        upper = unit(pose[:, 7 + side] - pose[:, 5 + side])
        fore = unit(pose[:, hand] - pose[:, 7 + side])
        chest = self.world['上半身2']
        upper_local = transform(transpose(chest), upper)
        lift = np.clip((upper_local[:, 2] + .46) * .23, -.10, .35)
        reach = np.clip(-upper_local[:, 1] * .20, -.13, .24)
        clavicle = chest @ Rotation.from_rotvec(np.stack([lift * 0, -sign * lift, -sign * reach], axis=1)).as_matrix()
        self.rotation(shoulder, clavicle, '上半身2')
        lateral = chest[:, :, 0] * sign
        inward = np.maximum(.21 - (upper * lateral).sum(1), 0)
        danger = np.clip(-upper_local[:, 2] * 2, 0, 1) * np.clip((upper_local[:, 1] + .59) * 3, 0, 1)
        upper = unit(upper + lateral * (inward * danger * .83)[:, None])
        axis = pose[:, 65 + side] - pose[:, 63 + side]
        pole = unit(axis) * .58 + fore - upper * (fore * upper).sum(1)[:, None]
        pole = blur(pole, 1.5)
        rest_upper = self.head(elbow) - self.head(arm)
        rest_fore = self.head(wrist) - self.head(elbow)
        normal = [0, -1, 0]
        upper_frame = basis(upper, pole)
        bend = np.arccos(np.clip((upper * fore).sum(1), -.918, .9995))
        fore_frame = upper_frame @ Rotation.from_euler('z', blur(bend, 1.1)[:, None]).as_matrix()
        actor = self.actor
        if (actor, side) in ((0, 0), (1, 1), (1, 0), (2, 1)):
            start = self.results['root/p'] + self.head('上半身')
            for parent, child in [('上半身', '上半身1'), ('上半身1', '上半身2'), ('上半身2', shoulder), (shoulder, arm)]:
                start += transform(self.world[parent], self.head(child) - self.head(parent))
            time = np.arange(FRAMES)
            raised = blur(((time >= 5529) & (time < 5557)).astype(float), 4)
            bow = blur((time >= 5570).astype(float), 6)
            joint = np.zeros_like(start)
            joint[:, 0] = -.385 if actor == 0 or (actor == 1 and side == 1) else .415
            joint[:, 1] = .41 - .10 * bow
            joint[:, 2] = 1.055 + .346 * raised - .157 * bow
            target = joint - start
            upper_length, lower_length = norm(rest_upper), norm(rest_fore)
            distance = np.clip(norm(target) - .052, .12, (upper_length + lower_length) * .996)
            pole = upper - unit(target) * (unit(target) * upper).sum(1)[:, None]
            pole += np.array([.04 * sign, .14, -.20])
            line = basis(target, blur(pole, 2.5))
            first = np.arccos(np.clip((distance**2 + upper_length**2 - lower_length**2) / (2 * distance * upper_length), -1, 1))
            last = np.arccos(np.clip((distance**2 + lower_length**2 - upper_length**2) / (2 * distance * lower_length), -1, 1))
            amount = blur((time >= 5508).astype(float), 4.5)
            def aim(original, angle):
                direction = (line @ Rotation.from_euler('z', angle[:, None]).as_matrix())[:, :, 0]
                source = original[:, :, 0]
                correction = unit(np.cross(source, direction)) * np.arccos(np.clip((source * direction).sum(1), -1, 1))[:, None]
                result = Rotation.from_rotvec(blur(correction * amount[:, None], 1.8)).as_matrix() @ original
                transition = blur(((time >= 5500) & (time <= 5580)).astype(float), 4)
                return blend(result, stable(result, 2.45), transition)
            upper_frame = aim(upper_frame, first)
            fore_frame = aim(fore_frame, -last)
        self.rotation(arm, upper_frame @ basis(rest_upper, normal).T, shoulder)
        forearm = fore_frame @ basis(rest_fore, normal).T
        self.rotation(elbow, forearm, arm)
        palm_forward = pose[:, hand - 9] - pose[:, hand]
        palm_width = pose[:, hand - 13] - pose[:, hand - 1]
        rest_palm = basis(self.head('中指１' + suffix) - self.head(wrist),
                          self.head('人指１' + suffix) - self.head('小指１' + suffix))
        palm = stable(basis(palm_forward, palm_width) @ rest_palm.T, 2.4)
        difference = transpose(forearm) @ palm
        roll_axis = unit(rest_fore)
        twist = np.clip(Rotation.from_matrix(difference).as_rotvec() @ roll_axis, -1.56, 1.56)
        twist = blur(median(twist, 5), 2.75)
        twist_bone = '手捩' + suffix
        twisted = forearm @ Rotation.from_rotvec(twist[:, None] * roll_axis).as_matrix()
        self.rotation(twist_bone, twisted, elbow)
        self.rotation(wrist, twisted @ stable(limit(transpose(twisted) @ palm, .88), 1.7), twist_bone)
        for finger, offset in zip(('人', '中', '薬', '小'), (13, 9, 5, 1)):
            base = hand - offset
            direction = unit(pose[:, base-1] - pose[:, base])
            tip = unit(pose[:, base-3] - pose[:, base-2])
            flex = np.arccos(np.clip((direction * tip).sum(1), -1, 1))
            flex = blur(median(flex, 5), 3.2).clip(.07, 2.25)
            for number, ratio in zip('１２３', (.28, .48, .30)):
                bone = finger + '指' + number + suffix
                axis = unit(self.head('小指１' + suffix) - self.head('人指１' + suffix)) * sign
                self.rotation(bone, Rotation.from_rotvec(axis * (ratio * flex)[:, None]).as_matrix())

    def legs(self):
        pose = self.pose
        pelvis = self.world['下半身']
        middle = (self.head('足.L') + self.head('足.R')) / 2
        hip = np.stack([transform(pelvis, self.head('足' + suffix) - middle) for suffix in ('.L', '.R')], axis=1)
        thigh = norm(self.head('ひざ.L') - self.head('足.L'))
        shin = norm(self.head('足首.L') - self.head('ひざ.L'))
        ankle = self.head('足首.L')
        length = thigh + shin
        captured = norm(pose[:, 9:11] - pose[:, 11:13]) + norm(pose[:, 11:13] - pose[:, 13:15])
        scale = length / blur(median(captured.mean(1), 9), 4).clip(.73, .91)
        soles = pose[:, 15:21].reshape(FRAMES, 2, 3, 3)
        toes = soles[:, :, :2].mean(2) - soles[:, :, 2]
        pitch = np.arctan2(-toes[:, :, 2], norm(toes[:, :, :2]))
        height = soles[:, :, :, 2].min(2)
        difference = (height - height.min(1)[:, None]) * scale[:, None]
        clearance = blur(np.maximum(difference - .032, 0), 1.15)
        lift = np.clip((height.min(1) + .84) * .55, 0, .12)
        impulse = np.maximum(lift - blur(lift, 5) - .016, 0)
        clearance += blur(impulse, 1)[:, None]
        pitch = blur(np.clip(pitch - .06, -.48, 1.32), 1.8)
        pitch *= np.clip(clearance * 8 + np.abs(pitch) * 1.45, 0, 1)
        targets = np.empty((FRAMES, 2, 3))
        foot_rotation = []
        for side, suffix in enumerate(('.L', '.R')):
            forward = blur(toes[:, side, :2], 2)
            heading = unit(-pelvis[:, :2, 1])
            along = (forward * heading).sum(1)
            across = forward[:, 0] * -heading[:, 1] + forward[:, 1] * heading[:, 0]
            angle = blur(np.arctan2(across, np.maximum(along, .055)).clip(-1.05, 1.05), 1.7)
            forward = heading * np.cos(angle[:, None]) + np.stack([-heading[:, 1], heading[:, 0]], axis=1) * np.sin(angle[:, None])
            yaw = np.arctan2(forward[:, 0], -forward[:, 1])
            rotation = Rotation.from_euler('ZX', np.stack([yaw, pitch[:, side]], axis=1)).as_matrix()
            foot_rotation.append(rotation)
            sole_z = (rotation[:, 2] @ (self.sole - ankle).T).min(1)
            targets[:, side, 2] = clearance[:, side] - sole_z + .00525
            step = pose[:, 13 + side, :2] * scale[:, None]
            desired = self.xy + step
            desired[:, 1] = blur(desired[:, 1], 1.75)
            targets[:, side, :2], contact = lock_steps(desired, clearance[:, side])
            self.test['contact' + suffix] = contact
        offset = targets[:, :, :2] - self.xy[:, None] - hip[:, :, :2]
        spread = norm(offset)
        offset *= np.minimum(1, .965 * length / np.maximum(spread, .001))[:, :, None]
        targets[:, :, :2] = self.xy[:, None] + hip[:, :, :2] + offset
        reach = np.sqrt((length * .999) ** 2 - norm(offset) ** 2)
        maximum = (targets[:, :, 2] + reach - hip[:, :, 2]).min(1)
        ideal = (targets[:, :, 2] - pose[:, 13:15, 2] * scale[:, None]).mean(1)
        center = np.minimum(maximum, np.maximum(ideal, maximum - .19 * length))
        center = np.minimum(maximum, blur(center, 1.55))
        center = np.maximum(center, maximum - np.clip(maximum - ideal + .022, 0, .19 * length))
        origin = np.column_stack([self.xy, center])
        pivot = self.head('下半身')
        self.results['root/p'] = origin - pivot - transform(pelvis, middle - pivot)
        self.test['hips'] = origin
        for side, suffix in enumerate(('.L', '.R')):
            upper, knee, foot = [name + suffix for name in ('足', 'ひざ', '足首')]
            start = origin + hip[:, side]
            end = targets[:, side]
            axis = unit(end - start)
            distance = norm(end - start).clip(abs(thigh - shin) + .002, length * .9999)
            source = pose[:, 11 + side] - pose[:, 9 + side]
            bend = source - axis * (axis * source).sum(1)[:, None]
            reference = -pelvis[:, :, 1] * .68 - foot_rotation[side][:, :, 1] * .32
            pole = blur(bend, 1.6) + reference * np.maximum(.026, .119 - norm(bend))[:, None]
            frame = basis(axis, pole)
            angle = np.arccos(((distance**2 + thigh**2 - shin**2) / (2 * distance * thigh)).clip(-1, 1))
            back = np.arccos(((distance**2 + shin**2 - thigh**2) / (2 * distance * shin)).clip(-1, 1))
            femur = frame @ Rotation.from_euler('z', angle[:, None]).as_matrix() @ basis(self.head(knee) - self.head(upper), [0,-1,0]).T
            tibia = frame @ Rotation.from_euler('z', -back[:, None]).as_matrix() @ basis(self.head(foot) - self.head(knee), [0,-1,0]).T
            self.rotation(upper, femur, '下半身')
            self.rotation(knee, tibia, upper)
            self.rotation(foot, foot_rotation[side], knee)
            self.test['ankle' + suffix] = end
            self.test['clearance' + suffix] = clearance[:, side]

    def solve(self, actor):
        self.actor = actor
        self.spine()
        self.legs()
        for side in range(2):
            self.arm(side)
        return {self.name + '/' + key: np.float32(value) for key, value in self.results.items()}


def main():
    if '--retrack' in sys.argv or not (OUT / 'dance_tracks.npz').exists():
        bodies, roots = tracks()
    else:
        with np.load(OUT / 'dance_tracks.npz') as data:
            bodies, roots = data['local'].astype(float), data['roots'].astype(float)
    rigs = json.loads((OUT / 'dance_rig.json').read_text(encoding='utf8'))
    motion, tests = {}, {}
    for actor, ((name, rig), body, root) in enumerate(zip(rigs.items(), bodies, roots, strict=True)):
        solver = Retarget(name, rig, body, root)
        motion.update(solver.solve(actor))
        tests.update({name + '/' + key: value for key, value in solver.test.items()})
        print(name, len(solver.results), 'root extents', np.percentile(solver.results['root/p'], [0,100], axis=0).round(3))
    np.savez_compressed(OUT / 'dance_motion.npz', **motion)
    np.savez_compressed(OUT / 'dance_targets.npz', **tests)


if __name__ == '__main__':
    main()
