import json
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter1d, median_filter
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / '制作' / '动作'
OUTPUT = ROOT / '制作' / '原生60帧'
SHOTS = [(0, 5), (32, 37), (87, 90), (115, 118), (124, 131)]
RIGS = json.loads((DATA / 'dance_rig.json').read_text('utf8'))
COCO = [0, 1, 2, 3, 4, 5, 6, 7, 8, 62, 41, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20]
FOCAL = np.hypot(1920, 1080)


def length(values):
    return np.linalg.norm(values, axis=-1)


def unit(values):
    return values / length(values)[..., None].clip(1e-8)


def smooth(values, sigma):
    return gaussian_filter1d(values, sigma, axis=0, mode='nearest')


def robust(values, sigma, bound):
    center = median_filter(values, size=(5,) + (1,) * (values.ndim - 1), mode='nearest')
    diff = values - center
    return smooth(center + diff * np.minimum(1., bound / length(diff).clip(1e-9))[..., None], sigma)


def interpolate(values, valid):
    keys = np.flatnonzero(valid)
    if not len(keys):
        raise ValueError('整个片段均无可靠观测')
    missing = np.flatnonzero(~valid)
    flat = values.reshape(len(values), -1).copy()
    for column in flat.T:
        column[missing] = np.interp(missing, keys, column[keys])
    return flat.reshape(values.shape)


def project(points):
    return points[..., :2] * FOCAL / points[..., 2:] + [960., 540.]


def load(full):
    names = ['试拍', '全曲'] if full else ['试拍']
    sources = DATA / '原片多源动捕'
    with np.load(sources / 'rtmw133.npz') as cache:
        reference = cache['points'][:, :, :23].astype(float)
        checksum = cache['source']
    with np.load(sources / 'observations60.npz') as cache:
        fused = cache['xy']
    times, samples = [], []
    for name in names:
        with np.load(OUTPUT / name / 'dense70.npz') as capture:
            if int(capture['done']) != len(capture['frame']) or capture['source'] != checksum or capture['actors'].tolist() != list('CBW'):
                raise ValueError('动捕数据不匹配')
            times.append(capture['frame'])
            samples.append(capture['camera_xyz'])
    frames = np.concatenate(times)
    order = frames.argsort()
    frames = frames[order]
    if full and not np.array_equal(frames, np.arange(11446)):
        raise ValueError('全曲时间轴有重叠或缺失')
    return frames, np.concatenate(samples)[order].astype(float), reference[frames], fused[frames]


class Calibration:
    def __init__(self, raw):
        held = raw[20:190]
        soles = held[:, :, 15:21]
        depth = np.nanmedian(soles[..., 2].mean(2), 0)
        down = np.nanmedian(soles[..., 1].max(2), 0)
        slope, height = np.polyfit(depth, down, 1)
        self.tilt = np.arctan(slope)
        self.camera = np.array([0., -np.median(depth), height * np.cos(self.tilt)])
        self.rotation = Rotation.from_euler('x', self.tilt - np.pi / 2).as_matrix()
        self.scales = []
        for actor, rig in enumerate(RIGS.values()):
            body = held[:, actor] @ self.rotation.T
            ground = body[:, 15:21, 2].min(1)
            measured = np.nanmedian(body[:, 5:7, 2].mean(1) - ground)
            rest = rig['bones']['腕.L'][2][3] - np.min(np.array(rig['sole'])[:, 2])
            self.scales.append(measured / rest)
        self.scales = np.array(self.scales)


def reconstruct(raw, reference, fused, camera, frames, actor=None):
    projected = project(raw[:, COCO])
    pixels = reference[..., :2].copy()
    pixels[reference[..., 2] < 2.5] = np.nan
    pixels[:, 5:17] = np.where(np.isfinite(fused), fused, pixels[:, 5:17])
    diff = pixels - projected
    errors = length(diff[:, [5, 6, 11, 12]])
    quality = np.where(np.isfinite(errors), errors, 30).mean(1)
    valid = np.isfinite(raw).all((1, 2)) & (quality < 53) & (frames < 11444)
    rejected = {0: [(4892, 4914)], 1: [(2764, 2777), (2798, 2813), (5829, 5838)],
                2: [(2816, 2849)]}
    for first, last in rejected.get(actor, []):
        valid &= (frames < first) | (frames > last)
    pixels[~valid] = np.nan
    center = raw[:, 9:11].mean(1)
    reference_center = project(center)
    residual = pixels[:, 11:13].mean(1) - reference_center
    correction = np.nan_to_num(residual) * np.clip(1-length(np.nan_to_num(residual)) / 55, 0, 1)[:, None]
    center_xy = interpolate(reference_center + .47 * correction, valid)
    depth = interpolate(center[:, 2], valid)
    depth = smooth(median_filter(depth, size=11, mode='nearest'), 10.)
    depth = smooth(np.clip(depth, smooth(depth, 22)-.28, smooth(depth, 22)+.28), 3.)
    root_uv = robust(center_xy, 2.3, 4.)
    root = np.column_stack(((root_uv-[960, 540])*depth[:, None]/FOCAL, depth))
    root = root @ camera.rotation.T + camera.camera
    local = raw - center[:, None]
    adjust = np.nan_to_num(diff)
    adjust *= np.clip((65-length(adjust))/46, 0, 1)[..., None]
    adjust *= raw[:, COCO, 2:] / FOCAL
    adjust[:, 11:13] = 0
    adjust[:, :5] *= .1
    adjust[:, 17:] *= .2
    local[:, COCO, :2] += .59 * adjust
    for start, wrist in [(21, 10), (42, 9)]:
        local[:, start:start+20, :2] += .59 * adjust[:, wrist: wrist+1]
    points = local @ camera.rotation.T
    across = points[:, 9, :2] - points[:, 10, :2]
    heading = np.interp(frames, frames[valid], np.unwrap(np.arctan2(across[valid, 1], across[valid, 0])))
    orientation = Rotation.from_euler('z', heading[:, None]).as_matrix()
    points = interpolate(points @ orientation, valid) @ orientation.swapaxes(1, 2)
    fast = robust(points, 1.85, .016)
    slow = robust(points, 5.5, .009)
    speed = smooth(length(np.gradient(fast, axis=0)), 2.3)
    active = np.clip((speed-.0014)/.008, 0, 1)[..., None]
    points = slow + (fast-slow) * active
    opening = np.clip((frames-207)/26, 0, 1)
    if frames[0] == 0:
        window = slice(15, 189)
        for values in (points, root):
            rest = np.median(values[window], axis=0)
            stable = rest + .3 * (smooth(values, 12)-rest)
            weight = (opening*opening*(3 - 2*opening)).reshape((-1,)+(1,)*(values.ndim-1))
            values[:] = stable + (values-stable)*weight
    return points, pixels, root, valid


def guide_hips(points, hips, rest, sole, scale):
    world = hips / scale
    ground = points[:, 15:21, 2].min(1)
    high = np.percentile(-ground, 85)
    reference_height = rest['下半身'][2] - np.min(sole[:, 2])
    stature = reference_height / high
    stance = (-ground - high) * stature
    measured = world[:, 2] - smooth(world[:, 2], 20.)
    transient = measured - (stance - smooth(stance, 20.))
    world[:, 2] = reference_height + stance + .78 * np.clip(transient, -.055, .22)
    return world
