import json
import shutil

import numpy as np

from dance_solve import transform, transpose
from dance_track import FRAMES, OUT, blur, norm
from dance_v4 import SIDES
from dance_v6 import project
from dance_v9 import fair, read
from dance_v14 import filtered
from dance_v15 import bounded, dot, projected_axes, turn
from dance_v16 import DEST as SOURCE, Dancer, INPUT, acceleration
from hands_v13 import _local, _write
from verify_v3 import interpolate


DEST = OUT/'第十七版'


def fit_wrists(dancer, observations):
    free = dancer.freedom()
    updates = {}
    rotations = dict(dancer.before)
    for index, side in enumerate(SIDES):
        points, _ = dancer.arm_geometry(side, dancer.before)
        wrist = points[:, 2]
        forearm = wrist-points[:, 1]
        scale = dancer.scale
        samples = interpolate(project(wrist*scale), True)
        residual = observations['xy'][:, dancer.actor, 4+index]-samples
        valid = np.isfinite(residual).all(1) & (norm(residual) < 24)
        quality = valid*(.3+.7*observations['flow_ok'][:, dancer.actor, 2+index])
        target = filtered(residual*quality[:, None], valid[:, None], 2.4)[::2]
        jacobian = np.cross(forearm[:, None], projected_axes(wrist*scale)*scale)
        inverse = np.linalg.solve(jacobian @ transpose(jacobian)+900*np.eye(2), target[..., None])
        offset = (transpose(jacobian) @ inverse)[..., 0]
        offset = bounded(fair(offset, 9), .045)*free[:, None]
        elbow, twist, hand = [part+side for part in ('ひじ', '手捩', '手首')]
        updates[side] = (elbow, twist, hand, offset, wrist, forearm)
        for bone in (elbow, twist):
            rotations[bone] = turn(offset) @ dancer.before[bone]

    initial = dancer.clearance(dancer.before)
    candidate = dancer.clearance(rotations)
    margin = np.maximum(.001, initial-.15)
    guard = np.clip(1-(initial-candidate).clip(0)/margin, 0, 1)
    guard = np.minimum(guard, blur(guard, 2.0))
    results = {}
    for side, (elbow, twist, hand, offset, wrist, forearm) in updates.items():
        delta = turn(offset*guard[:, None])
        arm = dancer.before['腕'+side]
        corrected_elbow = delta @ dancer.before[elbow]
        result = {elbow: transpose(arm) @ corrected_elbow,
                  hand: transpose(delta @ dancer.before[twist]) @ dancer.before[hand]}
        active = norm(offset*guard[:, None]) > 1e-8
        stability = {}
        for bone, rotation in result.items():
            before = acceleration(_local(dancer, bone))
            after = acceleration(rotation)
            stability[bone] = np.percentile([before, after], 95, axis=1).round(3).tolist()
            _write(dancer, bone, rotation, active)
        movement = transform(delta, forearm)-forearm
        pixel_shift = project((wrist+movement)*dancer.scale)-project(wrist*dancer.scale)
        results[side] = dict(active_frames=int(active.sum()),
                             peak_shift_px=round(float(norm(pixel_shift).max()), 3),
                             stability_p95_deg=stability)
    return results


def main():
    rigs = json.loads((OUT/'dance_rig.json').read_text('utf8'))
    motion = read(SOURCE/'dance_motion.npz')
    targets = read(SOURCE/'dance_targets.npz')
    with np.load(INPUT) as archive:
        observations = {key: archive[key] for key in ('xy', 'flow_ok', 'actors')}
    if observations['actors'].tolist() != list('CBW') or len(observations['xy']) != 2*FRAMES:
        raise ValueError('腕部观测缓存的身份或帧数不匹配')
    report = {}
    for actor, (name, rig) in enumerate(rigs.items()):
        dancer = Dancer(name, rig, actor, motion, targets)
        report[name] = fit_wrists(dancer, observations)
        print(name, report[name], flush=True)
    for key, values in motion.items():
        if not np.isfinite(values).all() or (key.endswith('/q') and dot(values[:-1], values[1:]).min() <= 0):
            raise ValueError(key)
    DEST.mkdir(exist_ok=True)
    np.savez_compressed(DEST/'dance_motion.npz', **{key: values.astype('f') for key, values in motion.items()})
    for filename in ('dance_targets.npz', 'reactions.npz', 'stage.json', '横跳候选.json'):
        shutil.copyfile(SOURCE/filename, DEST/filename)
    (DEST/'动作求解.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')


if __name__ == '__main__':
    main()
