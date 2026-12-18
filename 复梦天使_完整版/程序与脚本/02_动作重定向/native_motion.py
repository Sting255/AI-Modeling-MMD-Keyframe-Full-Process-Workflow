import sys

import numpy as np
from scipy.spatial.transform import Rotation

import native_hands
import native_legs
from native_source import (Calibration, FOCAL, OUTPUT, RIGS, SHOTS, guide_hips,
                           length, load, project, reconstruct, smooth, unit)

SIDES = ('.L', '.R')


def transpose(matrix):
    return matrix.swapaxes(-1, -2)


def apply(matrix, vector):
    return (matrix @ vector[..., None])[..., 0]


def dot(first, second):
    return (first * second).sum(-1)


def basis(axis, pole):
    first = unit(axis)
    third = unit(np.cross(first, pole))
    return np.stack((first, np.cross(third, first), third), axis=-1)


def quat(matrix):
    values = Rotation.from_matrix(matrix).as_quat()
    values[1:] *= np.cumprod(np.where(dot(values[1:], values[:-1]) < 0, -1, 1))[:, None]
    return values


def stable(matrix, sigma):
    return Rotation.from_quat(smooth(quat(matrix), sigma)).as_matrix()


def turn(vector):
    return Rotation.from_rotvec(vector).as_matrix()


def mix(start, end, weight):
    delta = Rotation.from_matrix(transpose(start) @ end).as_rotvec()
    return start @ turn(delta * np.asarray(weight)[..., None])


def ramp(values):
    weight = np.clip(values, 0., 1.)
    return weight * weight * (3 - 2 * weight)


def window(times, start, stop, width):
    return ramp((np.minimum(times-start, stop-times)+width) / width)


def upper_body(points):
    across = points[:, 5]-points[:, 6]
    waist = points[:, 9]-points[:, 10]
    spine = points[:, 5:7].mean(1)-points[:, 9:11].mean(1)
    upright = np.broadcast_to([0., 0., 1.], spine.shape)
    hips = stable(basis(waist, np.cross(.78*upright+.22*unit(spine), waist)), 2.1)
    shoulders = stable(basis(across, np.cross(spine, across)), 1.45)
    trunk = stable(basis(spine, across)[..., [1, 2, 0]], 1.15)
    chest = mix(trunk, shoulders, .4)
    pelvis = mix(hips, chest, .13)
    head = basis(points[:, 3]-points[:, 4], points[:, 3:5].mean(1)-points[:, 0])
    head = stable(head @ Rotation.from_euler('x', -.06).as_matrix(), 2.)
    offset = Rotation.from_matrix(transpose(chest) @ head).as_rotvec()
    offset *= np.minimum(1, 1.38 / length(offset).clip(1e-7))[:, None]
    head = chest @ turn(smooth(offset, 1.4))
    return {'下半身': pelvis, '上半身': mix(pelvis, trunk, .65),
            '上半身1': mix(pelvis, trunk, .89), '上半身2': chest,
            '首': mix(chest, head, .46), '頭': head}


def positions(trajectories, frames):
    coordinates = np.stack(trajectories, 1)
    time = frames / 60
    held = window(time, 34.55, 36.46, .46) + window(time, 183.55, 192., .52)
    depth = coordinates[:, :, 1]
    align = window(time, 34.6, 36.51, .88) + window(time, 183.55, 192., .95)
    depth += align[:, None] * (smooth(depth.mean(1, keepdims=True), 32)-depth)
    bow = frames >= 11025
    if bow.any():
        anchor = np.median(depth[(frames >= 11025) & (frames < 11110)])
        depth += ramp((frames-10980)/52)[:, None]*(anchor-depth)
    crossing_back = window(frames, 2820, 2847, 26)
    depth[:, 2] += crossing_back*np.maximum(1.18-depth[:, 2], 0)
    transfer = window(frames, 7975, 8065, 46)
    depth += transfer[:, None]*(smooth(depth, 19)-depth)
    stack = window(time, 116.14, 116.58, .58)
    for actor in (0, 1):
        lateral = smooth(coordinates[:, 2, 0], 5) + (.012 if actor == 0 else -.023)
        coordinates[:, actor, 0] += stack*(lateral-coordinates[:, actor, 0])
        level = window(time, 115.9, 116.75, .65)
        depth[:, actor] += level*(smooth(depth[:, actor], 38)-depth[:, actor])
    for first, second in [(0, 1), (0, 2), (1, 2)]:
        difference = coordinates[:, first, :2] - coordinates[:, second, :2]
        signs = np.where(smooth(difference[:, 1], 9) > 0., 1., -1.)
        crossing = ramp((.41 - abs(difference[:, 0])) / .31)
        required = np.sqrt(np.maximum(.48**2 - difference[:, 0]**2, 0.))
        extra = signs * np.maximum(0., required - abs(difference[:, 1]))
        shift = .5 * smooth(extra * crossing, 4)
        depth[:, first] += shift
        depth[:, second] -= shift
    return coordinates, held


class Performer:
    def __init__(self, actor, frames, source, camera, trajectory):
        self.name, rig = list(RIGS.items())[actor]
        self.actor = actor
        self.frames = frames
        self.scale = camera.scales[actor]
        self.camera = camera
        self.points, self.pixels, _, self.valid = source
        self.rest = {key: np.array(value)[:3, 3] for key, value in rig['bones'].items()}
        self.axes = {key: np.array(value)[:3, :3] for key, value in rig['bones'].items()}
        self.world = upper_body(self.points)
        hips = guide_hips(self.points, trajectory, self.rest, np.asarray(rig['sole']), self.scale)
        self.hips, legs = native_legs.solve(self.rest, self.points, self.pixels, hips,
                                              self.world['下半身'], frames, actor, self.scale)
        self.world.update(legs)
        self.local = {}
        self.arms = [self.prepare(side) for side in range(2)]

    def prepare(self, side):
        suffix = SIDES[side]
        sign = 1 - 2*side
        shoulder, upper, elbow, wrist = [name+suffix for name in ('肩', '腕', 'ひじ', '手首')]
        rest, world, points = self.rest, self.world, self.points
        chest = world['上半身2']
        neck = self.hips.copy()
        for parent, child in [('上半身','上半身1'), ('上半身1','上半身2'), ('上半身2',shoulder)]:
            neck += apply(world[parent], rest[child]-rest[parent])
        direction = unit(points[:, 7+side]-points[:, 5+side])
        forearm = unit(points[:, 62-21*side]-points[:, 7+side])
        reach = apply(transpose(chest), direction)
        shrug = apply(transpose(chest), points[:, 5+side]-points[:, 69])
        lift = np.clip(.31*(reach[:, 2]+.52) + .9*(shrug[:, 2]+.026), -.16, .53)
        ahead = np.clip(-reach[:, 1]*.29 - .7*shrug[:, 1], -.24, .42)
        world[shoulder] = chest @ turn(smooth(np.stack([lift*0, -sign*lift, -sign*ahead], 1), 2))
        origin = neck + apply(world[shoulder], rest[upper]-rest[shoulder])
        outward = chest[:, :, 0]*sign
        clearance = ramp((-reach[:, 2]-.24)/.43) * ramp((reach[:, 1]+.65)/.35)
        direction = unit(direction + outward * (clearance * np.maximum(.235-sign*reach[:, 0], 0.))[:, None])
        first, second = length(rest[elbow]-rest[upper]), length(rest[wrist]-rest[elbow])
        target = origin + first*direction + second*forearm
        cam = (target*self.scale - self.camera.camera) @ self.camera.rotation
        difference = self.pixels[:, 9+side] - project(cam)
        delta = np.nan_to_num(difference)
        correction = delta * ramp((98-length(delta))/55)[:, None]
        offset = np.column_stack([correction*cam[:, 2:]/FOCAL, np.zeros(len(cam))])
        target += .71 * smooth(offset, 2.45) @ self.camera.rotation.T / self.scale
        return origin, target, direction, forearm, first, second

    def arm(self, side, grip, amount):
        suffix = SIDES[side]
        sign = 1-2*side
        origin, target, direction, forearm, first, second = self.arms[side]
        rest, points = self.rest, self.points
        shoulder, upper, twist, elbow, roll, wrist = [name+suffix for name in ('肩','腕','腕捩','ひじ','手捩','手首')]
        bone = rest[elbow]-rest[upper]
        lower = rest[wrist]-rest[elbow]
        palm = rest['中指１'+suffix] - rest[wrist]
        shared = grip / self.scale - origin
        desired = (target-origin)*(1-amount[:, None]) + (shared-unit(shared)*length(palm))*amount[:, None]
        axis = unit(desired)
        distance = np.clip(length(desired), first*.64, (first+second)*.9985)
        along = (distance**2+first**2-second**2)/(2*distance)
        bend = np.sqrt(np.maximum(0., first**2-along**2))
        pole = points[:, 63+side]-points[:, 65+side]
        lateral = self.world['上半身2'][:, :, 0]*sign
        hint = .24*unit(pole) + .67*(direction-forearm) + .055*lateral
        hint += amount[:, None]*np.array([.1*sign, .09, -.55])
        hint = smooth(hint, 2.6)
        cross = np.cross(axis, hint)
        normal = unit(cross)
        for index in np.flatnonzero(length(cross) < .12):
            if index:
                prior = normal[index-1] - axis[index]*dot(normal[index-1], axis[index])
                normal[index] = unit(cross[index] + prior*(.12-length(cross[index])))
        normal = unit(np.cross(axis, np.cross(smooth(normal, 1.8), axis)))
        elbow_out = np.cross(normal, axis)
        first_dir = unit(axis*along[:, None] + elbow_out*bend[:, None])
        second_dir = unit(axis*distance[:, None]-first_dir*first)
        up = unit(np.cross(first_dir, normal))
        fore_up = unit(np.cross(second_dir, normal))
        rest_front = np.array([0., -1., 0.])
        arm_pose = stable(basis(first_dir, up) @ basis(bone, rest_front).T, 1.7)
        fore_pose = stable(basis(second_dir, fore_up) @ basis(lower, rest_front).T, 1.7)
        start = 42 - 21*side
        finger = points[:, start+11]-points[:, start+20]
        finger_axis = unit(smooth(finger, 2.7))
        span = smooth(points[:, start+7]-points[:, start+19], 3.)
        rest_span = rest['人指１'+suffix]-rest['小指１'+suffix]
        wrist_axis = unit(.64*finger_axis + .36*second_dir)
        wrist_axis = unit((1-amount[:, None])*wrist_axis+amount[:, None]*unit(shared))
        hand = basis(wrist_axis, span) @ basis(palm, rest_span).T
        local_hand = stable(transpose(fore_pose) @ hand, 3.2)
        lower_axis = unit(lower)
        relative = quat(local_hand)
        raw_twist = 2 * np.arctan2(relative[:, :3] @ lower_axis, relative[:, 3])
        twist_angle = np.arctan2(np.sin(raw_twist), np.cos(raw_twist))
        twist_angle = smooth(np.clip(twist_angle, -1.62, 1.62), 4.2)
        rolled = fore_pose @ turn(lower_axis*twist_angle[:, None])
        aimed = apply(rolled, unit(palm))
        hinge = np.cross(aimed, wrist_axis)
        swing = np.minimum(.95, np.arctan2(length(hinge), dot(aimed, wrist_axis)))
        hand_pose = turn(smooth(unit(hinge)*swing[:, None], 1.9)) @ rolled
        speed = np.r_[0., length(Rotation.from_matrix(transpose(hand_pose[:-1]) @ hand_pose[1:]).as_rotvec())]
        soften = smooth(ramp((speed-.16)/.13), 3.5)
        hand_pose = mix(hand_pose, stable(hand_pose, 3.6), np.minimum(1., 2.2*soften)*(1-amount))
        palm_axis = apply(hand_pose, unit(palm))
        final_wrist = origin + first*apply(arm_pose, unit(bone)) + second*apply(fore_pose, unit(lower))
        wanted = unit(grip/self.scale - final_wrist)
        swing_axis = np.cross(palm_axis, wanted)
        angle = np.arctan2(length(swing_axis), dot(palm_axis, wanted))
        adjust = unit(swing_axis) * np.minimum(angle, .31)[:, None]
        hand_pose = turn(smooth(adjust*amount[:, None]**4, 1.2)) @ hand_pose
        self.world.update({upper: arm_pose, twist: arm_pose, elbow: fore_pose,
                           roll: rolled, wrist: hand_pose})
        self.local.update(native_hands.solve(rest, points, hand_pose, self.frames, self.actor, side))

    def hand_extent(self, side, inward):
        wrist = '手首'+side
        bounds = []
        for digit in '親人中薬小':
            parent = wrist
            matrix = self.world[wrist]
            position = np.zeros_like(inward)
            for number in ('０１２' if digit == '親' else '１２３'):
                joint = digit+'指'+number+side
                segment = self.rest[joint]-self.rest[parent]
                position = position+apply(matrix, segment)
                bounds.append(dot(position, inward))
                matrix = matrix @ self.local[joint]
                parent = joint
            bounds.append(dot(position+.75*apply(matrix, segment), inward))
        return np.maximum.reduce(bounds)

    def separate_wrists(self):
        spans = [(3095, 3150), (3800, 3895), (4290, 4355), (4405, 4470),
                 (4525, 4590), (5110, 5195), (5365, 5435), (6330, 6390),
                 (9450, 9560), (10285, 10360), (10500, 10660)]
        if self.actor == 1:
            spans.append((1895, 2010))
        weight = np.maximum.reduce([window(self.frames, start, end, 16)
                                    for start, end in spans])
        free_hands = np.maximum(window(self.frames, 2210, 9690, 14),
                                window(self.frames, 9870, 10910, 14))
        weight = np.maximum(weight, free_hands)
        opening = window(self.frames, 0, 391, 18)[:, None]
        if not weight.any() and not opening.any():
            return
        lateral = self.world['上半身2'][:, :, 0]
        wrists = []
        for index, side in enumerate(SIDES):
            elbow, wrist = [self.rest[name+side] for name in ('ひじ', '手首')]
            upper = apply(self.world['腕'+side], elbow-self.rest['腕'+side])
            lower = apply(self.world['ひじ'+side], wrist-elbow)
            wrists.append(self.arms[index][0]+upper+lower)
        gap = wrists[0]-wrists[1]
        width = dot(gap, lateral)
        depth = length(gap-width[:, None]*lateral)
        clearance = (.114, .128, .122)[self.actor]
        reach = ramp((.235-depth)/.105)*ramp((width+.145)/.075)
        extent = self.hand_extent('.L', -lateral)+self.hand_extent('.R', lateral)
        correction = np.maximum(clearance, extent+.021)-width
        if self.actor == 0:
            correction += .014*window(self.frames, 3832, 3845, 10)
        if self.actor == 2:
            correction += .018*window(self.frames, 5135, 5147, 12)
        offset = (weight*reach*np.clip(correction, 0., .215))[:, None]*lateral
        if self.actor == 1:
            offset += (.063*window(self.frames, 1984, 2005, 14))[:, None]*self.world['上半身2'][:, :, 2]
        crossing = window(self.frames, 9773, 9791, 10)[:, None]
        forward = self.world['上半身2'][:, :, 1]
        vertical = self.world['上半身2'][:, :, 2]
        depth_gap = dot(gap, forward)[:, None]
        opening_shift = (-(.15+depth_gap)*forward-.018*vertical,
                         np.clip(.196-width, 0., .225)[:, None]*lateral,
                         (.185-depth_gap)*forward-.025*vertical)[self.actor]
        offset += opening*opening_shift
        if self.actor == 1:
            offset += .068*window(self.frames, 303, 307, 7)[:, None]*lateral
        exchange = window(self.frames, 10500, 10660, 16)
        extra = np.clip((.175, .20, .175)[self.actor]-width-correction.clip(0., .215), 0., .09)
        offset += (exchange*reach*extra)[:, None]*lateral
        margin = np.clip((.155, .174, .16)[self.actor]-width-correction.clip(0., .215), 0., .065)
        offset += (free_hands*(1.-exchange)*reach*margin)[:, None]*lateral
        if self.actor == 0:
            offset += .051*window(self.frames, 510, 515, 8)[:, None]*lateral
            offset += .037*window(self.frames, 3293, 3309, 9)[:, None]*lateral
            offset += .031*window(self.frames, 4235, 4590, 15)[:, None]*reach[:, None]*lateral
            for start, end in ((6459, 6466), (8751, 8761), (9030, 9036),
                               (9589, 9597), (10333, 10342)):
                offset += .034*window(self.frames, start, end, 9)[:, None]*lateral
        if self.actor == 1:
            offset += .058*window(self.frames, 528, 544, 9)[:, None]*lateral
            offset += .043*window(self.frames, 1370, 1400, 10)[:, None]*lateral
            offset += .072*window(self.frames, 1954, 2024, 11)[:, None]*lateral
            offset += .032*window(self.frames, 4325, 4370, 10)[:, None]*lateral
            offset += .085*window(self.frames, 7648, 7661, 9)[:, None]*lateral
        folded = window(self.frames, 7576, 7657, 12)[:, None]
        offset += folded*((-.084*vertical-.055*forward) if self.actor == 0 else
                          (.085*forward-.06*vertical) if self.actor == 1 else
                          (-.108*forward+.072*vertical))
        if self.actor == 2:
            offset += window(self.frames, 7586, 7597, 9)[:, None]*(-.146*forward+.119*vertical)
            offset += .036*window(self.frames, 9122, 9130, 8)[:, None]*lateral
            offset += .032*window(self.frames, 9574, 9580, 8)[:, None]*lateral
        elif self.actor == 1:
            offset += window(self.frames, 7633, 7652, 10)[:, None]*(.09*forward-.075*vertical)
        else:
            offset -= window(self.frames, 7655, 7662, 9)[:, None]*.095*vertical
        if self.actor == 1:
            offset += crossing*(.158*lateral-.058*forward-.035*vertical)
        else:
            offset += crossing*((.045*lateral-.182*forward-.088*vertical) if self.actor == 0
                                else (.168*lateral+.171*forward-.027*vertical))
        if self.actor == 0:
            release = window(self.frames, 9788, 9791, 6)[:, None]
            offset += release*(.024*lateral-.042*forward-.094*vertical)
        offset = smooth(offset, 2.5)
        if self.actor == 2:
            angle = .515*window(self.frames, 7588, 7594, 10)
            self.world['手首.R'] = turn(angle[:, None]*forward) @ self.world['手首.R']

        def swing(original, target):
            delta = np.cross(unit(original), unit(target))
            angle = np.arcsin(np.minimum(.34, length(delta)))
            return turn(smooth(unit(delta)*angle[:, None], 1.15))

        for index, side in enumerate(SIDES):
            upper = apply(self.world['腕'+side], self.rest['ひじ'+side]-self.rest['腕'+side])
            lower = wrists[index]-self.arms[index][0]-upper
            shift = (.5-index)*offset
            elbow_shift = .65*shift
            if self.actor == 2:
                elbow_shift += (.5-index)*window(self.frames, 7587, 7594, 9)[:, None]*(
                    -.14*lateral-.13*vertical)
            if self.actor != 1:
                elbow_shift = elbow_shift+(.5-index)*crossing*(.064*lateral+(.085 if self.actor == 2 else -.055)*forward)
            upper_turn = swing(upper, upper+elbow_shift)
            residual = shift+upper-apply(upper_turn, upper)
            lower_turn = swing(lower, lower+residual)
            remaining = residual+lower-apply(lower_turn, lower)
            upper_turn = swing(upper, apply(upper_turn, upper)+remaining)
            for bone in ('腕', '腕捩'):
                self.world[bone+side] = upper_turn @ self.world[bone+side]
            for bone in ('ひじ', '手捩'):
                self.world[bone+side] = lower_turn @ self.world[bone+side]

    def export(self):
        self.separate_wrists()
        parents = {'上半身1':'上半身', '上半身2':'上半身1', '首':'上半身2', '頭':'首'}
        for suffix in SIDES:
            for root, chain in [('上半身2', ('肩','腕','腕捩','ひじ','手捩','手首')), ('下半身', ('足','ひざ','足首','つま先'))]:
                parent = root
                for joint in chain:
                    parents[joint+suffix] = parent
                    parent = joint+suffix
        for key, matrix in self.world.items():
            self.local[key] = transpose(self.world[parents[key]]) @ matrix if key in parents else matrix
        hand_on_hip = (self.frames >= 2923) & (self.frames <= 2942)
        if self.actor != 0 and hand_on_hip.any():
            lock = ramp((self.frames-2940)/11) * ramp((3043-self.frames)/18)
            for bone, rotation in self.local.items():
                if bone.endswith('.L') and (bone.startswith(('肩', '腕', 'ひじ', '手')) or '指' in bone):
                    pose = stable(rotation[hand_on_hip], 6.)[min(12, hand_on_hip.sum()-1)]
                    self.local[bone] = mix(rotation, np.broadcast_to(pose, rotation.shape), lock)
        for actor, suffix, start, end, sigma in (
                (0, '.L', 355, 371, 5.), (2, '.R', 1053, 1113, 7.),
                (1, '.L', 6411, 6427, 4.), (1, '.R', 9882, 9892, 2.6)):
            if actor != self.actor:
                continue
            region = (self.frames >= start-40) & (self.frames <= end+40)
            if not region.any():
                continue
            weight = window(self.frames[region], start, end, 12)
            for part in ('肩', '腕', 'ひじ', '手捩', '手首'):
                rotation = self.local[part+suffix]
                rotation[region] = mix(rotation[region], stable(rotation[region], sigma), weight)
        output = {self.name+'/root/p': self.hips-self.rest['下半身']}
        for bone, matrix in self.local.items():
            axes = self.axes[bone]
            rotation = axes.T @ matrix @ axes
            if self.actor == 0 and bone == '手首.R':
                ease = window(self.frames, 6649, 6653, 8)+window(self.frames, 6674, 6674, 3)
                rotation = rotation @ turn(ease[:, None]*np.array([0., 0., -.04]))
            if self.frames[0] == 0 and (bone.startswith(('肩','腕','ひじ','手')) or '指' in bone):
                fixed = np.broadcast_to(stable(rotation[:180], 27)[min(85, len(rotation)-1)], rotation.shape)
                rotation = mix(fixed, rotation, .1+.9*ramp((self.frames-202)/27))
            output[self.name+'/'+bone+'/q'] = quat(rotation)[:, [3, 0, 1, 2]]
        return output


def section(raw, reference, fused, frames, camera):
    sources = [reconstruct(raw[:, actor], reference[:, actor], fused[:, actor], camera, frames, actor)
               for actor in range(3)]
    neutral = (frames >= 6970) & (frames <= 6985)
    if neutral.any():
        stance = np.median(sources[2][0][neutral], axis=0)
        for actor, start in enumerate((6954, 6936)):
            points, pixels, root, valid = sources[actor]
            size = np.median(length(points[valid, 5]-points[valid, 9])) / length(stance[5]-stance[9])
            weight = ramp((frames-start)/(6970-start))*ramp((7026-frames)/32)
            weight *= ~valid
            points += weight[:, None, None]*(stance*size-points)
            pixels[weight > 0] = np.nan
        for points, pixels, root, valid in sources:
            standing = smooth(window(frames, 6975, 6989, 17), 2.)[:, None]
            for side in (0, 1):
                hip, knee, ankle = (points[:, index+side] for index in (9, 11, 13))
                upper = length(knee-hip)
                lower = length(ankle-knee)
                direction = unit(ankle-hip)
                forward = np.array([0., -.125, 0.])
                new_knee = hip + upper[:, None]*unit(direction+forward)
                new_ankle = new_knee + lower[:, None]*unit(direction-forward)
                delta = standing*(new_ankle-ankle)
                knee += standing*(new_knee-knee)
                ankle += delta
                points[:, 15+3*side:18+3*side] += delta[:, None]
    coordinates, held = positions([source[2] for source in sources], frames)
    dancers = [Performer(actor, frames, source, camera, coordinates[:, actor])
               for actor, source in enumerate(sources)]
    for actor, dancer in enumerate(dancers):
        for side in range(2):
            neighbor = actor + 1 - 2*side
            if neighbor not in range(3):
                dancer.arm(side, np.zeros_like(dancer.hips), held*0.)
                continue
            partner = dancers[neighbor]
            pairs = [(dancer, side), (partner, 1-side)]
            if side:
                pairs.reverse()
            grip = smooth(np.mean([person.arms[index][1]*person.scale for person, index in pairs], axis=0), 1.8)
            for iteration in range(6):
                for person, index in pairs:
                    origin, _, _, _, first, second = person.arms[index]
                    reach = person.rest['中指１'+SIDES[index]]-person.rest['手首'+SIDES[index]]
                    maximum = (first+second+length(reach))*.988*person.scale
                    delta = grip-origin*person.scale
                    grip -= unit(delta)*np.maximum(length(delta)-maximum, 0.)[:, None]
            approach = window(frames / 60, 34.28, 34.36, .175)
            grip[:, 1] += (1-2*side) * (.001 + .09*approach)
            if actor == 1 and side == 1:
                grip[:, 1] -= .115*approach
            dancer.arm(side, grip, held)
    motion = {}
    for dancer in dancers:
        motion.update(dancer.export())
    motion['valid'] = np.stack([dancer.valid for dancer in dancers], 1)
    motion['frame'] = frames
    return motion


def main():
    full = '--full' in sys.argv
    frames, raw, reference, fused = load(full)
    camera = Calibration(raw)
    segments = []
    for segment in np.split(np.arange(len(frames)), np.flatnonzero(np.diff(frames)!=1)+1):
        times = frames[segment]
        motion = section(raw[segment], reference[segment], fused[segment], times, camera)
        keep = np.ones(len(times), bool) if full else np.any([(times >= start*60) & (times < end*60) for start, end in SHOTS], 0)
        segments.append({key: value[keep] for key, value in motion.items()})
        print('Source', times[0], times[-1], keep.sum(), 'measured', motion['valid'][keep].sum(0), flush=True)
    result = {key: np.concatenate([segment[key] for segment in segments]) for key in segments[0]}
    for key, values in result.items():
        if full and key.endswith(('/p', '/q')):
            values[11444:] = values[11443]
        if not np.isfinite(values).all():
            raise ValueError(key)
        if key.endswith('/q'):
            values[1:] *= np.cumprod(np.where(dot(values[1:],values[:-1])<0,-1,1))[:, None]
        if key.endswith(('/p', '/q')):
            result[key] = values.astype('f')
    if len(result['frame']) != (11446 if full else 1380):
        raise ValueError('时间轴长度异常')
    folder = OUTPUT / ('全曲' if full else '试拍')
    np.savez(folder / 'motion.npz', **result, camera=camera.camera, tilt=camera.tilt,
             scale=camera.scales, focal=FOCAL)
    print('Camera', camera.camera, camera.tilt, 'scales', camera.scales)


if __name__ == '__main__':
    main()
