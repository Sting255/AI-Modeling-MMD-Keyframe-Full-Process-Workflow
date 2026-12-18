import json
import shutil
from functools import lru_cache

import numpy as np
from scipy.ndimage import maximum_filter1d
from scipy.signal import find_peaks
from scipy.sparse import csr_matrix, diags, eye
from scipy.sparse.linalg import spsolve
from scipy.spatial.transform import Rotation

from dance_track import FRAMES, OUT, blur, norm, unit
from dance_solve import basis, transform, transpose
from dance_v2 import dot
from dance_v4 import SIDES, window
from dance_v6 import CAMERA, CAM_TO_WORLD, FOCAL, project
from dance_v9 import Dancer, fair, profile_for, read
from verify_v3 import interpolate


SOURCE = OUT / '第十三版'
DEST = OUT / '第十四版'
INPUT = OUT / '原片多源动捕' / 'observations60.npz'
FLOOR = .00525
FPS = 60


@lru_cache(maxsize=1)
def operators():
    frames = np.arange(FRAMES)
    indices = np.column_stack([frames-1, frames, frames+1, frames+2]).clip(0, FRAMES-1)
    weights = np.tile(np.array([-1, 9, 9, -1])/16, (FRAMES, 1))
    weights[-1] = [0, 1, 0, 0]
    rows = np.repeat(2*frames+1, 4)
    sample = csr_matrix((weights.ravel(), (rows, indices.ravel())), shape=(FRAMES*2, FRAMES))
    sample += csr_matrix((np.ones(FRAMES), (2*frames, frames)), shape=sample.shape)
    velocity = sample[1:] - sample[:-1]
    first = eye(FRAMES, format='csr')[1:] - eye(FRAMES, format='csr')[:-1]
    second = first[1:] - first[:-1]
    third = second[1:] - second[:-1]
    return sample, velocity, 2.8*(second.T @ second) + 8*(third.T @ third)


def filtered(values, valid, width):
    weight = blur(valid.astype(float), width)
    return blur(np.where(valid, values, 0.), width) / np.maximum(weight, 1e-6)


def flights(xy, rise, confidence, confirmed, active):
    length = len(xy)
    lift = np.zeros_like(rise)
    focus = np.zeros(length)
    events = []
    both = np.isfinite(rise).all(1)
    signal = np.where(both, rise.min(1), 0.)
    torso = xy[:, [0, 1, 6, 7], 1].mean(1)
    tracked = np.isfinite(torso)
    torso = filtered(torso, tracked, 1.5)
    for peak in find_peaks(signal, height=4.25, prominence=3.5, distance=15)[0]:
        if peak < 24 or peak >= length-24 or active[peak] < .99:
            continue
        core = slice(peak-5, peak+6)
        if both[core].sum() < 8 or confidence[core].mean(0).min() < .61 or not tracked[[peak-12, peak, peak+12]].all():
            continue
        shift = xy[peak+6, 10:, 0] - xy[peak-6, 10:, 0]
        rise_body = torso[[peak-12, peak+12]] - torso[peak]
        if not np.isfinite(shift).all() or rise_body.min() < 6 or rise_body.mean() < 16:
            continue
        subtle = signal[peak] < 5.5
        if subtle and (confirmed[core].mean(0).min() < .72 or rise_body.mean() < 24):
            continue
        if shift.prod() <= 0 or np.min(abs(shift)) < 11:
            continue
        if abs(shift).min() < .32*abs(shift).max():
            continue
        near = np.arange(peak-9, peak+10)
        strength = np.maximum(0, signal[near]-signal[peak]*.2)
        center = np.average(near, weights=strength).clip(peak-1.5, peak+1.5)
        width = np.sqrt(np.average((near-center)**2, weights=strength))*2.65
        radius = np.clip(width, 4.9, 5.6) if subtle else np.clip(width, 6.2, 8.1)
        span = np.arange(peak-23, peak+24)
        phase = (span-center)/radius
        arc = np.maximum(0, 1-phase**2)
        asymmetry = np.clip(rise[peak]/rise[peak].mean(), .76, 1.26)
        height = 4.905*(radius/FPS)**2
        lift[span] = np.maximum(lift[span], arc[:, None]*height*asymmetry)
        focus[span] = np.maximum(focus[span], np.clip((22-abs(span-center))/10, 0, 1))
        events.append(dict(peak=int(peak), start=round(float(center-radius), 2),
                           end=round(float(center+radius), 2), rise_px=round(float(signal[peak]), 2)))
    return blur(lift, 1.25), blur(focus, 1.6), events


def fit_ground_path(ankle, sole, scale, target, confidence, active):
    sample, velocity, penalty = operators()
    points = (sole + (sample @ ankle)[:, None])*scale
    heights = np.maximum(points[1:, :, 2], points[:-1, :, 2])
    support = heights.argmin(1)
    frames = np.arange(len(support))
    near = heights[frames, support] < .0195*scale
    delta = points[frames+1, support, :2] - points[frames, support, :2]
    weights = confidence + .035 + 500*(1-active)
    system = sample.T @ diags(weights) @ sample + penalty
    vector = sample.T @ (target*confidence[:, None])
    contact = velocity[near]
    original = delta[near]
    damping = np.minimum(.68, .165/FPS/np.maximum(norm(original), 1e-9))
    desired = original * (1+(damping-1)*active[1:][near])[:, None]
    system += 255*(contact.T @ contact)
    vector += 255*(contact.T @ (desired-original))
    correction = spsolve(system.tocsc(), vector)
    locked = np.zeros(len(original), bool)
    boundary = np.zeros_like(original)
    for iteration in range(8):
        step = original + contact @ correction
        fast = (norm(step) > .238/FPS) & ~locked & (active[1:][near] > .01)
        if not fast.any():
            break
        locked |= fast
        constrained = contact[locked]
        boundary[fast] = unit(step[fast])*(.201/FPS)-original[fast]
        correction = spsolve((system+14000*(constrained.T @ constrained)).tocsc(),
                             vector+14000*(constrained.T @ boundary[locked]))
    ankle[:, :2] += correction/scale


class Footwork(Dancer):
    def sole_path(self, side, profile):
        position = interpolate(self.motion[self.prefix+'root/p'], True)+self.head('下半身')
        world = np.eye(3)
        parent = '下半身'
        for name in ('下半身', '足'+side, 'ひざ'+side, '足首'+side):
            position += world @ (self.head(name)-self.head(parent))
            rest = self.bones[name][:3, :3]
            values = interpolate(self.motion[self.prefix+name+'/q'], True)
            local = Rotation.from_quat(values[:, [1, 2, 3, 0]]).as_matrix()
            world = world @ rest @ local @ rest.T
            parent = name
        deviation = position-interpolate(self.tests[self.prefix+'ankle'+side], True)
        return profile @ transpose(world)+deviation[:, None]

    def observe(self, data):
        self.xy = data['xy'][:, self.actor].astype(float)
        self.rise = data['foot_rise_px'][:, self.actor].astype(float)
        votes = data['sources'][:, self.actor, 10:]
        flow = data['flow_ok'][:, self.actor, -2:]
        valid = np.isfinite(self.xy[:, 10:, 0])
        self.confidence = valid*(.63+.37*flow)*(.85+.15*(votes > 3))
        self.active = (1-self.guard)*window(3.6, 183.5, .4)
        self.active *= 1-window(30.59, 32.27, .35)-window(100.73, 101.45, .3)
        self.previous = np.stack([self.tests[self.prefix+'clearance'+side] for side in SIDES], 1)*self.scale
        pivot = np.zeros(FRAMES, bool)
        for index, side in enumerate(SIDES):
            shoe = self.before['足首'+side]
            turn = Rotation.from_matrix(shoe[1:] @ transpose(shoe[:-1])).magnitude()
            pivot[:-1] |= (turn > np.deg2rad(9)) & (self.previous[:-1, index] < .014)
        self.active *= 1-blur(maximum_filter1d(pivot.astype(float), 13), 1.45)
        self.active60 = np.repeat(self.active, 2)
        confirmed = np.isin(votes, [7, 11, 13, 14, 15]) & flow
        self.flight, self.focus, self.events = flights(self.xy, self.rise, self.confidence, confirmed, self.active60)
        self.hips = self.tests[self.prefix+'hips'].copy()
        self.after['下半身'] = self.before['下半身']

    def shoe(self, index, side):
        foot = '足首'+side
        rotation = self.before[foot]
        profile = profile_for(self, foot)
        ankle = self.tests[self.prefix+'ankle'+side].copy()
        previous = self.previous[:, index]
        dense = interpolate(ankle, True)*self.scale
        depth = ((dense-CAMERA) @ CAM_TO_WORLD[:, 2])/FOCAL
        observed = self.xy[:, 10+index]
        error = np.nan_to_num(observed[:, 0]-project(dense)[:, 0])
        reliability = self.confidence[:, index]
        confidence = reliability/(1+(error/(42+60*self.focus))**6)
        horizontal = filtered(observed[:, 0], reliability > 0, 1.45)
        speed = abs(np.gradient(horizontal))
        rise = np.nan_to_num(self.rise[:, index])
        swing = np.clip((speed-1.65)/3, 0, 1)*np.clip((rise-3)/5, 0, 1)
        swing *= confidence*self.active60*(1-self.focus)
        swing *= np.clip((.03-np.repeat(self.previous[:, 1-index], 2))/.02, 0, 1)
        lift = np.maximum(self.flight[:, index], .034*blur(swing, 1.65))
        grounded = self.focus*np.clip((4-rise)/3, 0, 1)*np.clip((2-speed)/1.5, 0, 1)
        grounded *= np.isfinite(self.rise[:, index])*np.clip((.07-np.repeat(previous, 2))/.04, 0, 1)
        release = np.maximum(lift, np.repeat(previous, 2)*(1-blur(grounded, 1.65)))
        change = release-np.repeat(previous, 2)
        height = np.maximum(0, previous+fair(change[::2, None], 1.35)[:, 0])
        ankle[:, 2] = FLOOR + height/self.scale - (rotation[:, 2] @ profile.T).min(1)
        weight = self.active60*confidence
        gain = np.maximum.reduce([self.focus, np.clip(release/.04, 0, 1), np.clip(speed/6, 0, 1)])
        weight *= .35+1.5*gain+5*self.focus*np.clip((2-speed)/1.5, 0, 1)
        target = np.column_stack([np.clip(error*depth, -.26, .26), np.zeros(len(error))])
        fit_ground_path(ankle, self.sole_path(side, profile), self.scale, target, weight, self.active60)
        self.tests[self.prefix+'ankle'+side] = ankle
        self.tests[self.prefix+'clearance'+side] = height/self.scale
        self.tests[self.prefix+'contact'+side] = height < .008
        return ankle

    def balance(self, legs):
        center = (self.head('足.L')+self.head('足.R'))*.5
        pivot = self.head('下半身')
        pelvis = self.after['下半身']
        origin = self.hips.copy()
        depth = ((origin*self.scale-CAMERA) @ CAM_TO_WORLD[:, 2])/FOCAL/self.scale
        error = self.xy[:, 6:8].mean(1)-project(interpolate(origin, True)*self.scale)
        accepted = np.isfinite(error).all(1) & (norm(error) < 85)
        residual = filtered(error, accepted[:, None], 2.6)
        residual -= blur(residual, 19)
        move = np.clip(residual[::2]*depth[:, None], -.05, .05)*self.focus[::2, None]
        origin[:, 0] += .44*move[:, 0]
        origin[:, 2] += .28*self.flight[::2].min(1)/self.scale-.29*move[:, 1]
        offsets, limits, bends = [], [], []
        for side, ankle in zip(SIDES, legs):
            offset = transform(pelvis, self.head('足'+side)-center)
            offsets.append(offset)
            first = transform(self.before['足'+side], self.head('ひざ'+side)-self.head('足'+side))
            second = transform(self.before['ひざ'+side], self.head('足首'+side)-self.head('ひざ'+side))
            length = norm(first)+norm(second)
            bends.append(np.arccos(dot(unit(first), unit(second)).clip(-1, 1)))
            horizontal = norm((ankle-origin-offset)[:, :2])
            reach = np.maximum(.989*length, norm(first+second))
            limits.append(ankle[:, 2]-offset[:, 2]+np.sqrt(np.maximum(.001, reach**2-horizontal**2)))
        ceiling = np.minimum(*limits)
        for iteration in range(4):
            excess = np.maximum(0, origin[:, 2]-ceiling)
            origin[:, 2] -= 1.07*blur(maximum_filter1d(excess, 3), .93)
            changes = []
            for side, ankle, offset, prior in zip(SIDES, legs, offsets, bends):
                thigh = norm(self.head('ひざ'+side)-self.head('足'+side))
                shin = norm(self.head('足首'+side)-self.head('ひざ'+side))
                vector = ankle-origin-offset
                cosine = (norm(vector)**2-thigh**2-shin**2)/(2*thigh*shin)
                bend = np.arccos(cosine.clip(-1, 1))
                smooth = prior+fair((bend-prior)[:, None], 9)[:, 0]
                changes.append((np.cos(smooth)-cosine)*thigh*shin/np.maximum(.32, -vector[:, 2]))
            origin[:, 2] += .36*(changes[0]+changes[1])*self.active
        origin[:, 2] = np.minimum(origin[:, 2], ceiling)
        self.motion[self.prefix+'root/p'] = origin-pivot-transform(pelvis, center-pivot)
        self.tests[self.prefix+'hips'] = origin
        return [origin+offset for offset in offsets]

    def inverse(self, index, side, hip, ankle):
        upper, knee, foot = [part+side for part in ('足', 'ひざ', '足首')]
        thigh = self.head(knee)-self.head(upper)
        shin = self.head(foot)-self.head(knee)
        first = transform(self.before[upper], thigh)
        old = first+transform(self.before[knee], shin)
        guide = unit(first-unit(old)*dot(first, unit(old))[:, None])
        vector = ankle-hip
        length = norm(vector)
        if (length >= norm(thigh)+norm(shin)).any():
            raise ValueError(f'{self.prefix}{side} 腿长不足')
        frame = basis(vector, guide)
        along = (length**2+norm(thigh)**2-norm(shin)**2)/(2*length)
        bend = np.sqrt(np.maximum(0, norm(thigh)**2-along**2))
        offset = frame[:, :, 0]*along[:, None]+frame[:, :, 1]*bend[:, None]
        predicted = project((hip+offset)*self.scale)
        tangent = (project((hip+offset+.025*np.cross(unit(vector), offset))*self.scale)-predicted)/.025
        miss = self.xy[:, 8+index, 0]-interpolate(predicted, True)[:, 0]
        valid = np.isfinite(miss) & (abs(miss) < 48)
        error = filtered(miss, valid, 2)[::2]
        angle = tangent[:, 0]*error/(tangent[:, 0]**2+38**2)
        angle = fair((.20*np.tanh(angle/.20)*self.active*blur(valid.astype(float), 2)[::2])[:, None], 20)[:, 0]
        frame = Rotation.from_rotvec(unit(vector)*angle[:, None]).as_matrix() @ frame
        thigh_angle = np.arccos((along/norm(thigh)).clip(-1, 1))
        shin_angle = -np.arccos(((length-along)/norm(shin)).clip(-1, 1))
        for bone, parent, rest, turn in [(upper, '下半身', thigh, thigh_angle), (knee, upper, shin, shin_angle)]:
            matrix = frame @ Rotation.from_euler('z', turn[:, None]).as_matrix() @ basis(rest, [0, -1, 0]).T
            self.write(bone, matrix, parent, False)
        self.write(foot, self.before[foot], knee, False)

    def solve(self, data):
        self.observe(data)
        legs = [self.shoe(index, side) for index, side in enumerate(SIDES)]
        hips = self.balance(legs)
        for index, side in enumerate(SIDES):
            self.inverse(index, side, hips[index], legs[index])
        return self.events


def solve():
    rigs = json.loads((OUT/'dance_rig.json').read_text('utf8'))
    motion = read(SOURCE/'dance_motion.npz')
    targets = read(SOURCE/'dance_targets.npz')
    with np.load(INPUT) as archive:
        data = {key: archive[key] for key in ('actors', 'joints', 'flow_joints', 'xy', 'sources', 'flow_ok', 'foot_rise_px')}
    if (data['actors'].tolist() != list('CBW') or data['xy'].shape != (2*FRAMES, 3, 12, 2)
            or data['joints'].tolist() != list(range(5, 17)) or data['flow_joints'][-2:].tolist() != [15, 16]):
        raise ValueError('动捕输入的身份、关节或帧数不符')
    events = {}
    for actor, (name, rig) in enumerate(rigs.items()):
        solver = Footwork(name, rig, actor, motion, targets)
        events[name] = solver.solve(data)
        print(name, '横跳候选', [round(event['peak']/FPS, 3) for event in events[name]], flush=True)
    for key, values in motion.items():
        if not np.isfinite(values).all() or (key.endswith('/q') and dot(values[:-1], values[1:]).min() <= 0):
            raise ValueError(key)
    return motion, targets, events


def main():
    motion, targets, events = solve()
    DEST.mkdir(exist_ok=True)
    np.savez_compressed(DEST/'dance_motion.npz', **{key: values.astype('f') for key, values in motion.items()})
    np.savez_compressed(DEST/'dance_targets.npz', **targets)
    (DEST/'横跳候选.json').write_text(json.dumps(events, ensure_ascii=False, indent=2), encoding='utf8')
    for filename in ('reactions.npz', 'stage.json'):
        shutil.copyfile(SOURCE/filename, DEST/filename)


if __name__ == '__main__':
    main()
