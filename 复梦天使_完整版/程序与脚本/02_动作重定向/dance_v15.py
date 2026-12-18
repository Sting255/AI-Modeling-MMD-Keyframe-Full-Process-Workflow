import json
import shutil

import numpy as np
from scipy.ndimage import maximum_filter1d
from scipy.spatial.transform import Rotation

from dance_track import FRAMES, OUT, blur, norm, unit
from dance_solve import basis, transform, transpose
from dance_v2 import dot
from dance_v4 import SIDES, window
from dance_v6 import CAMERA, CAM_TO_WORLD, FOCAL, project
from dance_v9 import Dancer, fair, read
from dance_v14 import DEST as SOURCE, INPUT, filtered
from hands_v13 import _local, _write
from verify_v3 import interpolate


DEST = OUT/'第十五版'
SPINE = ('上半身', '上半身1', '上半身2')
RATIOS = (.36, .72, 1.)


def turn(vector):
    return Rotation.from_rotvec(vector).as_matrix()


def bounded(vector, limit):
    magnitude = norm(vector)
    return unit(vector)*(limit*np.tanh(magnitude/limit))[:, None]


def projected_axes(points):
    camera = (points-CAMERA) @ CAM_TO_WORLD
    distance = camera[..., 2:]
    axes = CAM_TO_WORLD.T[:2] - (camera[..., :2]/distance)[..., None]*CAM_TO_WORLD[:, 2]
    return axes*(FOCAL/distance[..., None])


class Performance(Dancer):
    def arm_geometry(self, side, rotations):
        chain = [*SPINE]+[part+side for part in ('肩', '腕', 'ひじ', '手捩', '手首')]
        position = self.motion[self.prefix+'root/p']+self.head(chain[0])
        points = []
        for parent, child in zip(chain, chain[1:]):
            position = position+transform(rotations[parent], self.head(child)-self.head(parent))
            points.append(position)
        vectors = np.diff(np.stack([self.motion[self.prefix+'root/p']+self.head(chain[0]), *points], 1), axis=1)
        return np.stack([points[3], points[4], points[6]], 1), vectors

    def clearance(self, rotations):
        arms, palms = [], []
        for side in SIDES:
            joints, _ = self.arm_geometry(side, rotations)
            arms.append(joints)
            ray = transform(rotations['手首'+side], self.head('中指１'+side)-self.head('手首'+side))
            palms.append(joints[:, 2:3]+ray[:, None]*np.array([0., .7, 1.6])[None, :, None])
        distances = []
        for joints, palm in zip(arms, reversed(palms)):
            for segment in range(2):
                start = joints[:, segment:segment+1]
                ray = joints[:, segment+1:segment+2]-start
                along = (dot(palm-start, ray)/dot(ray, ray)).clip(0, 1)
                distances.append(norm(palm-start-ray*along[..., None]).min(1))
        return np.min(distances, axis=0)*self.scale

    def observations(self, data, points):
        observed = data['xy'][:, self.actor, :8].astype(float)
        projected = project(points*self.scale)
        sample = interpolate(projected.reshape(FRAMES, -1), True).reshape(-1, 8, 2)
        error = observed-sample
        visible = np.isfinite(error).all(-1)
        valid = visible & (norm(error) < [68, 68, 65, 65, 72, 72, 85, 85])
        filtered_error = filtered(error, valid[..., None], 1.26)
        rhythmic = filtered_error-filtered(filtered_error, valid[..., None], 13)
        residual = filtered_error.copy()
        residual[:, 6:] = rhythmic[:, 6:]*.8
        shoulder = filtered_error[:, :2].mean(1, keepdims=True)
        residual[:, :2] = .38*filtered_error[:, :2]+.42*shoulder+.20*rhythmic[:, :2]
        residual[:, :2] += .18*rhythmic[:, :2]
        residual[:, 2:6] += .08*rhythmic[:, 2:6]
        confidence = valid.astype(float)
        confidence[:, 2:6] *= .64+.36*data['flow_ok'][:, self.actor, :4]
        confidence /= 1+(np.nan_to_num(norm(error))/[48, 48, 39, 39, 41, 41, 59, 59])**4
        confidence[:, :2] *= visible[:, :2].all(1, keepdims=True)
        confidence[:, 6:] *= visible[:, 6:].all(1, keepdims=True)
        return residual[::2], blur(confidence, 1.6)[::2]

    def fit(self, data):
        positions = np.empty((FRAMES, 8, 3))
        jacobian = np.zeros((FRAMES, 8, 2, 23))
        geometry = []
        for index, side in enumerate(SIDES):
            joints, vectors = self.arm_geometry(side, self.before)
            positions[:, index:6:2] = joints
            positions[:, 6+index] = self.hips+transform(self.before['下半身'], self.head('足'+side)-self.center)
            geometry.append(vectors)
        axes = projected_axes(positions*self.scale)*self.scale
        jacobian[:, :, :, :2] = axes[:, :, :, [0, 2]]
        for index, vectors in enumerate(geometry):
            lever = np.sum(vectors[:, :3]*np.array(RATIOS)[None, :, None], axis=1)
            for endpoint in range(3):
                joint = index+2*endpoint
                jacobian[:, joint, :, 2:5] = np.cross(lever[:, None], axes[:, joint])
                for segment in range(endpoint+1):
                    start = 5+9*index+3*segment
                    arm = vectors[:, 3+segment] if segment < 2 else vectors[:, 5:].sum(1)
                    jacobian[:, joint, :, start:start+3] = np.cross(arm[:, None], axes[:, joint])
        error, quality = self.observations(data, positions)
        freedom = np.repeat([.007/self.scale, .009/self.scale, .036, .080, .078, .094, .080, .078, .094],
                            [1, 1, 3, 3, 3, 3, 3, 3, 3])
        weights = quality*np.array([.80, .80, 1.15, 1.15, 1.6, 1.6, .53, .53])
        matrix = (jacobian*freedom*weights[:, :, None, None]).reshape(FRAMES, 16, -1)
        target = (error*weights[..., None]).reshape(FRAMES, 16, 1)
        solution = np.linalg.solve(matrix @ transpose(matrix)+np.eye(16)*12, target)
        offsets = (transpose(matrix) @ solution)[:, :, 0]*freedom
        offsets[:, :2] = fair(offsets[:, :2], 14)
        offsets[:, 2:5] = fair(offsets[:, 2:5], 7)
        offsets[:, 5:] = fair(offsets[:, 5:], 5.2)
        return offsets*self.free[:, None]

    def support(self, offsets):
        pelvis = self.before['下半身']
        self.after['下半身'] = pelvis
        delta = np.zeros_like(self.hips)
        delta[:, [0, 2]] = bounded(offsets, .011/self.scale)
        legs = []
        freedom = np.ones(FRAMES)
        for side in SIDES:
            upper, knee, foot = [part+side for part in ('足', 'ひざ', '足首')]
            first = transform(self.before[upper], self.head(knee)-self.head(upper))
            second = transform(self.before[knee], self.head(foot)-self.head(knee))
            old = first+second
            maximum = np.maximum(.987*(norm(first)+norm(second)), norm(old))
            margin = np.maximum(0, maximum**2-norm(old)**2)
            along = dot(old, delta)
            distance = dot(delta, delta)
            bound = (along+np.sqrt(along**2+margin*distance))/np.maximum(distance, 1e-15)
            freedom = np.minimum(freedom, np.where(distance > 1e-14, bound, 1))
            legs.append((upper, knee, foot, first, second, old))
        strength = np.minimum(freedom, blur(freedom, 1.25))
        for upper, knee, foot, first, second, old in legs:
            stretch = norm(old)/(norm(first)+norm(second))
            strength *= blur(np.clip((.992-stretch)/.035, .08, 1.), 1.1)
        delta *= strength[:, None]
        self.motion[self.prefix+'root/p'] += delta
        self.tests[self.prefix+'hips'] = self.hips+delta
        for upper, knee, foot, first, second, old in legs:
            guide = unit(first-unit(old)*dot(unit(old), first)[:, None])
            new = old-delta
            old_basis, new_basis = basis(old, guide), basis(new, guide)
            distance = norm(new)
            along = (distance**2+norm(first)**2-norm(second)**2)/(2*distance)
            for bone, parent, vector, length, sign in ((upper, '下半身', first, along, 1),
                                                        (knee, upper, second, distance-along, -1)):
                angle = np.arccos((length/norm(vector)).clip(-1, 1))
                prior = np.arccos(dot(unit(old), unit(vector)).clip(-1, 1))
                change = Rotation.from_euler('z', (sign*(angle-prior))[:, None]).as_matrix()
                self.write(bone, new_basis @ change @ transpose(old_basis) @ self.before[bone], parent, False)
            self.write(foot, self.before[foot], knee, False)

    def upper(self, offsets):
        spine = bounded(offsets[:, :3], .068)
        for bone, parent, ratio in zip(SPINE, (None, *SPINE[:2]), RATIOS):
            self.write(bone, turn(spine*ratio) @ self.before[bone], parent, False)
        for bone, parent, ratio in [('首', '上半身2', .45), ('頭', '首', .12)]:
            self.write(bone, turn(spine*ratio) @ self.before[bone], parent, False)
        for index, side in enumerate(SIDES):
            start = 3+index*9
            collar, upper, forearm = np.split(offsets[:, start:start+9], 3, axis=1)
            parent = '上半身2'
            for part, vector, limit in [('肩', collar, .14), ('腕', upper, .16), ('ひじ', forearm, .18),
                                         ('手捩', forearm, .18), ('手首', forearm*.44, .1)]:
                bone = part+side
                self.write(bone, turn(bounded(vector, limit)) @ self.before[bone], parent, False)
                parent = bone

    def hand(self, index, side, data, capture, cues):
        frames = capture['frame']
        samples = capture['world'][:, self.actor, index] @ CAM_TO_WORLD.T
        valid = data['hands_ok'][:, self.actor, index] & np.isfinite(samples).all((1, 2))
        samples = np.nan_to_num(samples)
        front = samples[:, 9]-samples[:, 0]
        across = samples[:, 5]-samples[:, 17]
        current = self.after['手首'+side]
        palm = basis(self.head('中指１'+side)-self.head('手首'+side), self.head('人指１'+side)-self.head('小指１'+side))
        prior = current[frames//2] @ palm
        valid &= (norm(front) > .035) & (norm(np.cross(front, across)) > .001)
        valid &= (dot(unit(front), prior[:, :, 0]) > .28) & (dot(unit(across), prior[:, :, 1]) > -.05)
        protect = np.zeros(FRAMES)
        for cue in cues:
            if cue['actor'] == self.actor and cue['side'] == index:
                protect[cue['begin']-1:cue['end']] = 1
        active = self.free*(1-.95*blur(protect, 1.5))
        weights = np.zeros(FRAMES*2)
        weights[frames] = valid
        density = blur(weights, 2.2)[::2]
        weight = blur(np.clip((density-.33)/.60, 0, 1), .85)*active

        def sample(values):
            dense = np.zeros((FRAMES*2, values.shape[1]))
            dense[frames] = values
            return filtered(dense, weights[:, None] > 0, 2.2)[::2]

        if not valid.any():
            return dict(confirmed=0, adjusted_keys=0, max_wrist_deg=0.)
        desired = basis(front[valid], across[valid]) @ palm.T
        residual = np.zeros_like(front)
        residual[valid] = Rotation.from_matrix(desired @ transpose(current[frames[valid]//2])).as_rotvec()
        correction = fair(bounded(sample(residual), .47)*(.62*weight[:, None]), 2.3)*active[:, None]
        self.write('手首'+side, turn(correction) @ current, '手捩'+side, False)
        flex = (2*index-1)*palm[:, 1]
        for digit, label in enumerate('親人中薬小'):
            start = 1+4*digit
            directions = unit(np.diff(samples[:, start:start+4], axis=1))
            angles = np.arccos(dot(directions[:, :-1], directions[:, 1:]).clip(-1, 1))
            measured = sample(angles)
            targets = np.column_stack([.53*measured[:, 0], measured[:, 0], measured[:, 1]])
            for segment, number in enumerate('０１２' if digit == 0 else '１２３'):
                if digit == 0 and segment == 0:
                    continue
                bone = label+'指'+number+side
                local = Rotation.from_matrix(_local(self, bone)).as_rotvec()
                target = targets[:, segment].clip(.02, [1.05, 1.48, .93][segment])
                change = .40*np.tanh((target-local @ flex)/.4)*weight
                local += (.30 if digit == 0 else .56)*change[:, None]*flex
                _write(self, bone, turn(local), weight > 0)
        return dict(confirmed=int(valid.sum()), adjusted_keys=int((weight > .05).sum()),
                    max_wrist_deg=round(float(np.degrees(norm(correction).max())), 2))

    def solve(self, data, capture, cues):
        self.hips = self.tests[self.prefix+'hips'].copy()
        self.center = (self.head('足.L')+self.head('足.R'))*.5
        self.free = (1-self.guard)*window(3.6, 183.1, .35)
        for first, last in [(22.7, 24.22), (34, 36.8), (79.7, 80.8), (122.9, 124.4)]:
            self.free *= 1-window(first, last, .23)
        offsets = self.fit(data)
        self.upper(offsets[:, 2:])
        separation = np.minimum(self.clearance(self.before), self.clearance(self.after))
        risk = np.clip((.16-separation)/.06, 0, 1)
        clearance_weight = 1-blur(maximum_filter1d(risk, 7), 1.1)
        self.free *= clearance_weight
        offsets[:, 5:] *= clearance_weight[:, None]
        self.support(offsets[:, :2])
        self.upper(offsets[:, 2:])
        return {side: self.hand(index, side, data, capture, cues) for index, side in enumerate(SIDES)}


def main():
    rigs = json.loads((OUT/'dance_rig.json').read_text('utf8'))
    cues = json.loads((OUT/'hand_cues.json').read_text('utf8'))
    motion = read(SOURCE/'dance_motion.npz')
    targets = read(SOURCE/'dance_targets.npz')
    with np.load(INPUT) as archive:
        data = {key: archive[key] for key in ('xy', 'flow_ok', 'hands_ok', 'hand_frame', 'actors', 'source')}
    with np.load(INPUT.parent/'mp_hands21.npz') as archive:
        capture = {key: archive[key] for key in ('frame', 'world', 'actors', 'source')}
    if (data['source'] != capture['source'] or not np.array_equal(data['hand_frame'], capture['frame'])
            or data['actors'].tolist() != list('CBW') or capture['actors'].tolist() != list('CBW')):
        raise ValueError('手势与身体动捕的片源、帧号或身份不一致')
    report = {}
    for actor, (name, rig) in enumerate(rigs.items()):
        performer = Performance(name, rig, actor, motion, targets)
        report[name] = performer.solve(data, capture, cues)
        print(name, report[name], flush=True)
    for key, values in motion.items():
        if not np.isfinite(values).all() or (key.endswith('/q') and dot(values[:-1], values[1:]).min() <= 0):
            raise ValueError(key)
    DEST.mkdir(exist_ok=True)
    np.savez_compressed(DEST/'dance_motion.npz', **{key: values.astype('f') for key, values in motion.items()})
    np.savez_compressed(DEST/'dance_targets.npz', **targets)
    (DEST/'手势融合.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    for filename in ('reactions.npz', 'stage.json', '横跳候选.json'):
        shutil.copyfile(SOURCE/filename, DEST/filename)


if __name__ == '__main__':
    main()
