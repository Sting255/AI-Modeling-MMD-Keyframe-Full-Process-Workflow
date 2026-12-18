import json
import shutil

import numpy as np
from scipy.ndimage import maximum_filter1d
from scipy.spatial.transform import Rotation

from dance_solve import basis, transform, transpose
from dance_track import FRAMES, OUT, blur, norm, unit
from dance_v4 import SIDES, window
from dance_v6 import CAM_TO_WORLD
from dance_v9 import fair, read, smooth
from dance_v14 import filtered
from dance_v15 import DEST as SOURCE, INPUT, Performance, bounded, dot, turn
from hands_v13 import _local, _write


DEST = OUT/'第十六版'


def angle(before, after):
    return np.degrees(np.arccos(dot(before, after).clip(-1, 1)))


def acceleration(matrix):
    velocity = Rotation.from_matrix(matrix[1:] @ transpose(matrix[:-1])).as_rotvec()
    return np.degrees(norm(np.diff(velocity, axis=0)))


class Dancer(Performance):
    def freedom(self):
        free = (1-self.guard)*window(3.6, 183.1, .35)
        for first, last in [(22.7, 24.22), (34., 36.8), (79.7, 80.8), (122.9, 124.4)]:
            free *= 1-window(first, last, .25)
        crowded = np.clip((.20-self.clearance(self.before))/.085, 0, 1)
        return free*(1-blur(maximum_filter1d(crowded, 7), 1.5))

    def stabilize(self, free):
        results = {}
        for part, strength, gain in [('肩', 1.5, .30), ('腕', 2.5, .48), ('ひじ', 3.4, .56),
                                     ('手捩', 2.7, .40), ('手首', 2.6, .42)]:
            samples = []
            for side in SIDES:
                bone = part+side
                original = _local(self, bone)
                softened = smooth(original, strength)
                residual = Rotation.from_matrix(softened @ transpose(original)).as_rotvec()
                weight = free*gain
                result = turn(bounded(residual, .11)*weight[:, None]) @ original
                _write(self, bone, result, weight > 0)
                samples.append([acceleration(original), acceleration(result)])
            results[part] = np.percentile(np.concatenate(samples, axis=1), 95, axis=1).round(3).tolist()
        return results

    def fingers(self, index, side, free, frames, world, pixels, valid, cues):
        hands = np.nan_to_num(world[:, self.actor, index].astype(float))
        screen = np.nan_to_num(pixels[:, self.actor, index].astype(float))
        front = hands[:, 9]-hands[:, 0]
        across = hands[:, 5]-hands[:, 17]
        palm = basis(self.head('中指１'+side)-self.head('手首'+side),
                     self.head('人指１'+side)-self.head('小指１'+side))
        observed = basis(front, across)
        current = self.before['手首'+side][frames//2] @ palm
        good = valid[:, self.actor, index].copy()
        good &= (norm(front) > .035) & (norm(np.cross(front, across)) > .001)
        good &= (dot(unit(front), current[:, :, 0]) > .32) & (dot(unit(across), current[:, :, 1]) > .04)
        guard = np.zeros(FRAMES)
        for cue in cues:
            if cue['actor'] == self.actor and cue['side'] == index:
                guard[cue['begin']-1:cue['end']] = 1
        free = free*(1-.65*blur(guard, 2.0))
        report = {}
        for digit, label in enumerate('親人中薬小'):
            start = 1+4*digit
            segments = np.diff(hands[:, start:start+4], axis=1)
            pixels_length = norm(np.diff(screen[:, start:start+4], axis=1))
            ratio = norm(segments)/np.maximum(norm(segments).sum(1, keepdims=True), 1e-8)
            usable = good & (ratio.min(1) > .10) & (ratio.max(1) < .64)
            quality = .38+.62*np.clip((pixels_length-1.8)/3.6, 0, 1)
            observed_local = transform((palm @ transpose(observed))[:, None], unit(segments))
            bones = [label+'指'+number+side for number in ('０１２' if digit == 0 else '１２３')]
            heads = np.asarray([self.head(bone) for bone in bones])
            offsets = np.diff(heads, axis=0)
            rays = unit(np.vstack([offsets, offsets[-1]]))
            original_parent = parent = np.broadcast_to(np.eye(3), (FRAMES, 3, 3))
            before, after, counts = [], [], []
            for segment, bone in enumerate(bones):
                original = _local(self, bone)
                original_world = original_parent @ original
                if digit == 0 and segment == 0:
                    original_parent = parent = original_world
                    continue
                original_ray = transform(original_world, rays[segment])
                predicted = transform(parent @ original, rays[segment])
                correctable = dot(predicted[frames//2], observed_local[:, segment]) > .22
                weight = np.zeros(FRAMES*2)
                weight[frames] = usable*correctable*quality[:, segment]
                density = blur(weight, 2.3)[::2]
                strength = free*np.clip((density-.33)/.54, 0, 1)
                target = np.zeros((FRAMES*2, 3))
                target[frames] = observed_local[:, segment]
                goal = unit(filtered(target*weight[:, None], weight[:, None] > 0, 2.3)[::2])
                cross = np.cross(predicted, goal)
                delta = unit(cross)*np.arctan2(norm(cross), dot(predicted, goal))[:, None]
                limit = (.20, .28, .22)[segment] * (.68 if digit == 0 else 1.)
                correction = fair(bounded(delta, limit)*(.66*strength[:, None]), 4.5)
                correction *= strength[:, None]
                solved = turn(correction) @ parent @ original
                _write(self, bone, transpose(parent) @ solved, strength > 0)
                active = (strength[frames//2] > .15) & (weight[frames] > 0)
                before.extend(angle(original_ray[frames[active]//2], observed_local[active, segment]))
                after.extend(angle(transform(solved, rays[segment])[frames[active]//2],
                                   observed_local[active, segment]))
                counts.append(int(active.sum()))
                original_parent, parent = original_world, solved
            report[label] = dict(samples=sum(counts), direction_deg=[
                round(float(np.median(values)), 2) if len(values) else None for values in (before, after)])
        return report


def main():
    rigs = json.loads((OUT/'dance_rig.json').read_text('utf8'))
    cues = json.loads((OUT/'hand_cues.json').read_text('utf8'))
    motion = read(SOURCE/'dance_motion.npz')
    targets = read(SOURCE/'dance_targets.npz')
    with np.load(INPUT) as archive:
        observations = {key: archive[key] for key in ('hands_ok', 'hand_frame', 'actors', 'source')}
    with np.load(INPUT.parent/'mp_hands21.npz') as archive:
        capture = {key: archive[key] for key in ('frame', 'world', 'pixels', 'actors', 'source')}
    if (observations['source'] != capture['source'] or not np.array_equal(observations['hand_frame'], capture['frame'])
            or observations['actors'].tolist() != list('CBW') or capture['actors'].tolist() != list('CBW')):
        raise ValueError('手部缓存的片源、身份或帧号不匹配')
    world = capture['world'] @ CAM_TO_WORLD.T
    results = {}
    for actor, (name, rig) in enumerate(rigs.items()):
        dancer = Dancer(name, rig, actor, motion, targets)
        free = dancer.freedom()
        stability = dancer.stabilize(free)
        for side in SIDES:
            dancer.chain([part+side for part in ('肩', '腕', 'ひじ', '手捩', '手首')], '上半身2')
        hands = {side: dancer.fingers(index, side, free, capture['frame'], world, capture['pixels'],
                                      observations['hands_ok'], cues) for index, side in enumerate(SIDES)}
        results[name] = dict(stability_p95_deg=stability, fingers=hands)
        print(name, results[name], flush=True)
    for key, values in motion.items():
        if not np.isfinite(values).all() or (key.endswith('/q') and dot(values[:-1], values[1:]).min() <= 0):
            raise ValueError(key)
    DEST.mkdir(exist_ok=True)
    np.savez_compressed(DEST/'dance_motion.npz', **{key: values.astype('f') for key, values in motion.items()})
    for filename in ('dance_targets.npz', 'reactions.npz', 'stage.json', '横跳候选.json'):
        shutil.copyfile(SOURCE/filename, DEST/filename)
    (DEST/'动作求解.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf8')


if __name__ == '__main__':
    main()
