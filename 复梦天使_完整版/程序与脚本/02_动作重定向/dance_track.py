from pathlib import Path
import json

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter1d, median_filter
from scipy.spatial.transform import Rotation


BASE = Path(__file__).resolve().parents[1]
OUT = BASE / '制作' / '动作'
FRAMES = 5723
FOCAL = np.hypot(1920, 1080)
COCO = [0, 1, 2, 3, 4, 5, 6, 7, 8, 62, 41, 9, 10, 11, 12, 13, 14]
ORDER = {0: 'CBW', 248: 'CW', 253: 'BCW', 340: 'BW', 343: 'CBW',
         373: 'CBW', 375: 'BW', 378: 'BCW', 392: 'BW', 399: 'BWC',
         462: 'WC', 463: 'WBC', 467: 'WC', 468: 'WCB', 470: 'CWB',
         472: 'CB', 474: 'CBW', 756: 'CB', 757: 'CWB', 763: 'CB',
         765: 'WCB', 786: 'WC', 788: 'WBC', 794: 'WC', 796: 'BWC',
         816: 'BW', 817: 'BCW', 824: 'BW', 826: 'CBW', 972: 'CW',
         973: 'BCW', 1148: 'CW', 1150: 'BCW', 1159: 'BW', 1160: 'W',
         1168: 'BW', 1169: 'BWC', 1219: 'BC', 1220: 'WBC',
         1328: 'BC', 1329: 'BWC', 1336: 'BC', 1338: 'BCW',
         1341: 'CW', 1342: 'CBW'}


def norm(values):
    return np.linalg.norm(values, axis=-1)


def unit(values):
    return values / np.maximum(norm(values), 1e-8)[..., None]


def blur(values, sigma):
    return gaussian_filter1d(values, sigma, axis=0, mode='nearest')


def median(values, width):
    return median_filter(values, size=(width,) + (1,) * (values.ndim - 1), mode='nearest')


def fill(values, bad):
    good = np.flatnonzero(~bad)
    result = values.copy()
    if bad.any():
        result[bad] = PchipInterpolator(good, values[good])(np.flatnonzero(bad).clip(good[0], good[-1]))
    return result


def expand(values, sigma):
    times = np.arange(len(values)) * 3
    return blur(PchipInterpolator(times, values)(np.minimum(np.arange(FRAMES), times[-1])), sigma)


def identities():
    raw = json.loads((BASE / 'pose' / 'raw_all.json').read_text(encoding='utf8'))
    frames = raw['frames']
    lookup = np.full((len(frames), 3), -1, dtype=int)
    pose = np.full((len(frames), 3, 17, 3), np.nan)
    order = ORDER[0]
    for index, frame in enumerate(frames):
        people = frame['people']
        hips = np.array([np.mean(np.array(person['keypoints'])[11:13, 0]) for person in people])
        indices = [entry for entry in np.argsort(hips) if hips[entry] < 1440]
        order = ORDER.get(index, order)
        for label, entry in zip(order, indices, strict=True):
            actor = 'CBW'.index(label)
            lookup[index, actor] = entry
            pose[index, actor] = people[entry]['keypoints']
    return lookup, pose


def clean(points, reference, actor):
    hips = points[:, 9:11].mean(1)
    projected = points[:, COCO, :2] * FOCAL / points[:, COCO, 2:] + [960, 540]
    error = norm(projected[:, [5, 6, 11, 12]].mean(1) - reference[:, [5, 6, 11, 12], :2].mean(1))
    bad = ~np.isfinite(hips[:, 0]) | (error > 50) | (hips[:, 2] < 4.2) | (hips[:, 2] > 10.5)
    for first, last in [[(373, 380), (391, 399), (1160, 1170), (816, 818), (826, 827)],
                        [(247, 253), (461, 462), (467, 468), (793, 795), (1156, 1170), (1340, 1341)],
                        [(470, 474), (761, 764), (1328, 1330), (1335, 1338)]][actor]:
        bad[first:last+1] = True
    torso = points[:, 5:7].mean(1) - hips
    leg = norm(points[:, 9:11] - points[:, 11:13]) + norm(points[:, 11:13] - points[:, 13:15])
    bad |= (norm(torso) < .32) | (leg.min(1) < .61) | (leg.max(1) > 1.03)
    lateral = unit(points[:, 5] - points[:, 6]) + unit(points[:, 9] - points[:, 10])
    facing = unit(fill(lateral, bad))
    for width, threshold in [(3, -.18), (5, -.5)]:
        bad |= (facing * unit(median(facing, width))).sum(1) < threshold
        facing = unit(fill(lateral, bad))
    center = fill(hips, bad)
    relative = points - hips[:, None]
    local = fill(relative, bad)
    for joints, shoulder, wrist, coco in [(list(range(42, 63)) + [7, 63, 65], 5, 62, 9),
                                         (list(range(21, 42)) + [8, 64, 66], 6, 41, 10)]:
        mismatch = norm(projected[:, coco] - reference[:, coco, :2])
        impulse = norm(local[:, wrist] - median(local[:, wrist], 3))
        rejected = ((mismatch > 85) & (reference[:, coco, 2] > .72) & (impulse > .105)) | (impulse > .43)
        local[:, joints] = fill(relative[:, joints], rejected | bad)
    local = Rotation.from_euler('x', -86.4, degrees=True).apply(local.reshape(-1, 3)).reshape(local.shape)
    print('CBW'[actor], 'interpolated', bad.sum(), 'torso reprojection percentiles',
          np.nanpercentile(error, [50, 95, 99]).round(1), 'front flips',
          np.flatnonzero((np.diff(facing, axis=0)**2).sum(1) > 1.75))
    return local, center, bad


def placement(local, center, bad):
    foot = local[:, 13:15].copy()
    depth = center[:, 2]
    lower = np.argmin(foot[:, :, 2], axis=1)
    support = foot[np.arange(len(foot)), lower]
    bottom = (center[:, 1] - support[:, 2] + .063 * support[:, 1]) / (depth + support[:, 1])
    floor_z = .63 / np.maximum(bottom - .063, .055) - support[:, 1]
    proxy = .68 * depth + .32 * floor_z
    proxy = fill(proxy, bad | (abs(proxy - median(proxy, 7)) > .52))
    depth_est = blur(median(proxy, 5), 2.65)
    lateral = center[:, 0] / depth * (.42 * depth_est + 3.98)
    lateral = blur(fill(lateral, abs(lateral - median(lateral, 3)) > .095), .65)
    return np.stack([lateral * 1.27, (depth_est - 6.85) * .61], axis=1)


def tracks():
    lookup, pose = identities()
    data = np.load(BASE / 'pose' / 'mhr70.npy').astype(float)
    assert data.shape == (1908, 3, 70, 3)
    ordered = data[np.arange(len(data))[:, None], lookup]
    ordered[lookup < 0] = np.nan
    bodies, roots, missing = [], [], []
    for actor in range(3):
        local, center, bad = clean(ordered[:, actor], pose[:, actor], actor)
        bodies.append(expand(local, 1.22))
        roots.append(expand(placement(local, center, bad), 1.4))
        missing.append(bad)
    roots = np.stack(roots)
    frames = np.arange(FRAMES)
    fade = blur((frames < 125).astype(float), 7)
    roots += (roots[:, :90].mean(1)[:, None] - roots) * fade[None, :, None]
    bow = blur((frames >= 5501).astype(float), 9)
    formation = np.array([[-.79, .57], [.02, .51], [.81, .57]])
    roots += (formation[:, None] - roots) * bow[None, :, None]
    crossing = blur(((frames >= 3478) & (frames <= 3499)).astype(float), 7)
    roots[1, :, 0] += (-.07 - roots[1, :, 0]) * crossing
    roots[1, :, 1] += (1.67 - roots[1, :, 1]) * crossing
    roots[0, :, 0] *= 1 - .94 * crossing
    for iteration in range(4):
        for left, right in [(0, 1), (1, 2), (0, 2)]:
            delta = roots[left] - roots[right]
            repel = unit(delta) * np.maximum(.72 - norm(delta), 0)[:, None]
            correction = blur(repel, 3) * .5
            roots[left] += correction
            roots[right] -= correction
    np.savez_compressed(OUT / 'dance_tracks.npz', lookup=lookup, interpolated=missing,
                        local=np.float32(bodies), roots=np.float32(roots))
    return np.stack(bodies), roots


if __name__ == '__main__':
    tracks()
