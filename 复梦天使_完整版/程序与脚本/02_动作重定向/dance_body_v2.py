import numpy as np
from scipy.spatial.transform import Rotation

from dance_solve import Retarget, basis, blend, limit, stable, torso, transform, transpose
from dance_track import blur, fill, norm, unit


def _dot(first, second):
    return (first * second).sum(axis=-1)


def _ramp(values, low, high):
    fraction = np.clip((values - low) / (high - low), 0, 1)
    return fraction**2 * (3 - 2 * fraction)


def _responsive(frames, sigma, threshold):
    speed = Rotation.from_matrix(transpose(frames[:-1]) @ frames[1:]).magnitude()
    peaks = np.maximum(np.r_[0, speed], np.r_[speed, 0])
    weight = _ramp(blur(peaks, 1.6), threshold, threshold * 1.85)
    return blend(stable(frames, sigma), stable(frames, 2.15), weight)


def _elbow_frame(upper, fore, marker, length):
    along = _dot(upper, fore).clip(-1, 1)
    projected = fore - upper * along[:, None]
    guide = unit(marker)
    guide -= upper * _dot(guide, upper)[:, None]
    straight = _ramp(along, .83, .995)
    pole = projected + guide * (.07 + .78 * straight)[:, None]
    weak = norm(pole) < .12
    if weak.any() and np.count_nonzero(~weak) >= 2:
        pole = fill(pole, weak)
    missing = norm(np.cross(upper, pole)) < 1e-5
    pole[missing] = np.eye(3)[np.argmin(abs(upper[missing]), axis=1)]

    frame = basis(upper, pole)
    previous, current = upper[:-1], upper[1:]
    reference = frame[:-1, :, 1]
    transport = _dot(reference, current) / np.maximum(1 + _dot(previous, current), 1e-6)
    reference = reference - (previous + current) * transport[:, None]
    roll = np.arctan2(-_dot(reference, frame[1:, :, 2]), _dot(reference, frame[1:, :, 1]))
    phase = np.r_[0, np.cumsum(roll)]
    rapid = _ramp(blur(np.r_[0, abs(roll)], 1.7), .16, .38)
    strength = np.maximum(rapid, .42 * straight)
    smooth = blur(phase, .85) * (1 - strength) + blur(phase, 2.6) * strength
    frame = frame @ Rotation.from_euler('x', (smooth - phase)[:, None]).as_matrix()
    bend = np.arctan2(_dot(projected, frame[:, :, 1]), along).clip(.035, 2.73)
    frame = _responsive(frame, .65, .25)
    compressed = 1 - _ramp(length / np.median(length), .68, .91)
    correction = np.clip(blur(compressed, 1.55) * 1.6, 0, 1)
    bend = blur(bend, .8) * (1 - correction) + blur(bend, 2.15) * correction
    return frame, frame @ Rotation.from_euler('z', bend[:, None]).as_matrix()


class Expressive(Retarget):
    def spine(self):
        super().spine()
        pose = self.pose
        time = np.arange(len(pose))
        self._dance = 1 - _ramp(time, 5440, 5490)
        pelvis = self.world['下半身']
        across = pose[:, 5] - pose[:, 6]
        vertical = pose[:, 5:7].mean(1) - pose[:, 9:11].mean(1)
        chest = _responsive(torso(across, vertical), .72, .16)
        accent = limit(transpose(stable(chest, 4.5)) @ chest, .23)
        chest = blend(chest, chest @ accent, .16)
        shift = blur(self.xy, 7) - blur(self.xy, 1.8)
        lean = np.column_stack([-shift[:, 1], shift[:, 0], np.zeros(len(pose))])
        lean *= np.minimum(1.25, .055 / np.maximum(norm(lean), 1e-6))[:, None]
        for bone, parent, fraction, weight in [('上半身', None, .55, 1.),
                                               ('上半身1', '上半身', .81, .68),
                                               ('上半身2', '上半身1', 1., .24)]:
            target = Rotation.from_rotvec(lean * weight).as_matrix() @ blend(pelvis, chest, fraction)
            self.rotation(bone, blend(self.world[bone], target, self._dance), parent)

        chest = self.world['上半身2']
        face = basis(pose[:, 3] - pose[:, 4], pose[:, 3:5].mean(1) - pose[:, 0])
        face = _responsive(face @ Rotation.from_euler('x', -.065).as_matrix(), 1., .15)
        head = chest @ limit(transpose(chest) @ face, 1.25)
        neck = blend(chest, head, .44)
        self.rotation('首', blend(self.world['首'], neck, self._dance), '上半身2')
        self.rotation('頭', blend(self.world['頭'], head, self._dance), '首')

    def arm(self, side):
        pose = self.pose
        suffix = ('.L', '.R')[side]
        sign = (1, -1)[side]
        shoulder, arm, elbow, wrist = [base + suffix for base in ('肩', '腕', 'ひじ', '手首')]
        rest_upper = self.head(elbow) - self.head(arm)
        rest_fore = self.head(wrist) - self.head(elbow)
        upper = unit(pose[:, 7 + side] - pose[:, 5 + side])
        captured = pose[:, (62, 41)[side]] - pose[:, 7 + side]
        fore = unit(captured)
        marker = pose[:, 65 + side] - pose[:, 63 + side]
        chest = self.world['上半身2']
        local = transform(transpose(chest), upper)
        lift = np.clip((local[:, 2] + .46) * .23, -.10, .35)
        reach = np.clip(-local[:, 1] * .20, -.13, .24)
        shrug = transform(transpose(chest), pose[:, 5 + side] - pose[:, 5:7].mean(1))[:, 2]
        lift += self._dance * (.105 * (local[:, 2] + .46) + 1.6 * shrug).clip(-.08, .14)
        reach += self._dance * (-.085 * local[:, 1] + .26 * (reach - blur(reach, 4)))
        angles = np.stack([np.zeros_like(lift), -sign * lift, -sign * reach], axis=1)
        self.rotation(shoulder, chest @ Rotation.from_rotvec(angles).as_matrix(), '上半身2')

        lateral = chest[:, :, 0] * sign
        inward = np.maximum(.21 - _dot(upper, lateral), 0)
        danger = np.clip(-local[:, 2] * 2, 0, 1) * np.clip((local[:, 1] + .59) * 3, 0, 1)
        upper = unit(upper + lateral * (inward * danger * .83)[:, None])
        upper_frame, fore_frame = _elbow_frame(upper, fore, marker, norm(captured))
        if np.any(self._dance < 1):
            self._curtain_call(side, shoulder, arm, upper, fore, marker, rest_upper, rest_fore,
                               upper_frame, fore_frame)
        normal = [0, -1, 0]
        self.rotation(arm, upper_frame @ basis(rest_upper, normal).T, shoulder)
        forearm = fore_frame @ basis(rest_fore, normal).T
        self.rotation(elbow, forearm, arm)
        self.hands(side, forearm, rest_fore)

    def _curtain_call(self, side, shoulder, arm, upper, fore, marker, rest_upper, rest_fore,
                      upper_frame, fore_frame):
        tail = slice(5400, None)
        time = np.arange(len(upper))[tail]
        upper, fore = upper[tail], fore[tail]
        along = _dot(upper, fore)
        pole = unit(marker[tail]) * .58 + fore - upper * along[:, None]
        original = basis(upper, blur(pole, 1.5))
        bend = np.arccos(along.clip(-.918, .9995))
        lower = original @ Rotation.from_euler('z', blur(bend, 1.1)[:, None]).as_matrix()
        if (self.actor, side) in ((0, 0), (1, 1), (1, 0), (2, 1)):
            start = self.results['root/p'][tail] + self.head('上半身')
            chain = ['上半身', '上半身1', '上半身2', shoulder, arm]
            for parent, child in zip(chain, chain[1:]):
                start += transform(self.world[parent][tail], self.head(child) - self.head(parent))
            raised = blur(((time >= 5529) & (time < 5557)).astype(float), 4)
            bow = blur((time >= 5570).astype(float), 6)
            joint = np.zeros_like(start)
            joint[:, 0] = -.385 if self.actor == 0 or (self.actor == 1 and side == 1) else .415
            joint[:, 1] = .41 - .10 * bow
            joint[:, 2] = 1.055 + .346 * raised - .157 * bow
            target = joint - start
            upper_length, lower_length = norm(rest_upper), norm(rest_fore)
            distance = np.clip(norm(target) - .052, .12, (upper_length + lower_length) * .996)
            pole = upper - unit(target) * _dot(unit(target), upper)[:, None]
            pole += np.array([.04 * (1 - 2 * side), .14, -.20])
            line = basis(target, blur(pole, 2.5))
            amount = blur((time >= 5508).astype(float), 4.5)
            transition = blur(((time >= 5500) & (time <= 5580)).astype(float), 4)

            def aim(frame, length, other, sign):
                cosine = (distance**2 + length**2 - other**2) / (2 * distance * length)
                angle = sign * np.arccos(cosine.clip(-1, 1))
                direction = (line @ Rotation.from_euler('z', angle[:, None]).as_matrix())[:, :, 0]
                source = frame[:, :, 0]
                correction = unit(np.cross(source, direction)) * np.arccos(_dot(source, direction).clip(-1, 1))[:, None]
                result = Rotation.from_rotvec(blur(correction * amount[:, None], 1.8)).as_matrix() @ frame
                return blend(result, stable(result, 2.45), transition)

            original = aim(original, upper_length, lower_length, 1)
            lower = aim(lower, lower_length, upper_length, -1)
        upper_frame[tail] = blend(original, upper_frame[tail], self._dance[tail])
        fore_frame[tail] = blend(lower, fore_frame[tail], self._dance[tail])
