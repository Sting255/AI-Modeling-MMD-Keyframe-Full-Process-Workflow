import json
import numpy as np
from scipy.signal import find_peaks
from scipy.ndimage import gaussian_filter1d, percentile_filter

from capture_extra import ACTORS, BASE, DEST, VIDEO, digest, save


JOINTS = np.arange(5, 17)
MP = [11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28]
SAM = [5, 6, 7, 8, 62, 41, 9, 10, 11, 12, 13, 14]


def load(name, source):
    with np.load(DEST / name) as archive:
        if archive['source'] != source or not np.array_equal(archive['actors'], ACTORS):
            raise ValueError(name)
        return {key: archive[key] for key in archive.files}


def distance(first, second):
    return np.linalg.norm(first-second, axis=-1)


def combine(reference, whole, body, dense):
    shape = reference.shape[:2]
    samples = np.full((*shape, 12, 4, 2), np.nan, 'f')
    valid = whole['valid']
    pose = whole['points'][:, :, JOINTS]
    old = reference[:, :, JOINTS]
    samples[..., 0, :] = np.where(old[..., 2:] > .55, old[..., :2], np.nan)
    samples[..., 1, :] = np.where(pose[..., 2:] >= 2.8, pose[..., :2], np.nan)
    quality = body['quality'][:, :, MP].min(-1)
    clear = (quality >= .6) & body['accepted'][..., None]
    samples[body['frame'], :, :, 2] = np.where(clear[..., None], body['pixels'][:, :, MP], np.nan)
    camera = dense['intrinsics']
    points = dense['camera_xyz'][:, :, SAM]
    projection = points[..., :2] / points[..., 2:] * camera[0, 0] + camera[:2, 2]
    samples[dense['frame'], :, :, 3] = projection
    samples[~valid] = np.nan
    for axis, limit in enumerate((1920, 1080)):
        coord = samples[..., axis]
        samples[(coord < 0) | (coord >= limit)] = np.nan
    height = whole['boxes'][..., 3]-whole['boxes'][..., 1]
    radius = np.clip(.042*height, 16, 36)[..., None, None, None]
    connected = distance(samples[..., :, None, :], samples[..., None, :, :]) <= radius
    votes = connected.sum(-1)
    winner = votes.argmax(-1)
    selected = np.take_along_axis(connected, winner[..., None, None], axis=-2).squeeze(-2)
    selected &= votes.max(-1)[..., None] >= 2
    weights = selected * np.float32([1, 1, .65, .8])
    fused = np.where(selected[..., None], samples, 0) * weights[..., None]
    fused = fused.sum(-2) / np.maximum(weights.sum(-1, keepdims=True), 1e-6)
    fused[~selected.any(-1)] = np.nan
    bits = (selected * np.uint8([1, 2, 4, 8])).sum(-1, dtype=np.uint8)
    return fused, bits


def jump_cues(sole):
    bottom = np.max(sole[..., 1], axis=-1)
    measured = np.isfinite(bottom).all(-1)
    signals = np.full_like(bottom, np.nan)
    for actor in range(3):
        known = np.flatnonzero(measured[:, actor])
        if not len(known):
            continue
        for side in range(2):
            trace = np.interp(np.arange(len(bottom)), known, bottom[known, actor, side])
            ground = percentile_filter(trace, percentile=90, size=35, mode='nearest')
            signals[:, actor, side] = gaussian_filter1d(ground-trace, 1.15)
    signals[~measured] = np.nan
    events = {}
    for start, actor in [(88.2, 0), (174.5, 1)]:
        first = round(start*60)
        combined = np.min(signals[first:first+60, actor], axis=-1)
        peaks, _ = find_peaks(np.nan_to_num(combined), distance=15, height=6, prominence=4)
        events[str(start)] = [dict(seconds=round((first+int(peak))/60, 3),
                                   both_raise_px=round(float(combined[peak]), 1)) for peak in peaks]
    return signals, events


def main():
    source = digest(VIDEO)
    whole = load('rtmw133.npz', source)
    body = load('mp_pose33.npz', source)
    hands = load('mp_hands21.npz', source)
    dense = load('dense70.npz', source)
    flow = load('flow60.npz', source)
    reference = np.load(BASE / '第六版' / 'rtmpose60.npy')
    if len(reference) != 11446 or whole['done'] != len(reference) or dense['done'] != len(dense['frame']):
        raise ValueError('数据不完整')
    fused, sources = combine(reference, whole, body, dense)
    flow_joints = flow['joints'] - 5
    displacement = np.diff(fused[:, :, flow_joints], axis=0)
    flow_ok = np.zeros_like(flow['support'], dtype=bool)
    flow_ok[1:] = ((distance(displacement, flow['delta'][1:]) <= 8)
                   & (distance(flow['anchor'][:-1, ..., :2], fused[:-1, :, flow_joints]) <= 14))
    feet = whole['points'][:, :, 17:23].reshape(len(fused), 3, 2, 3, 3)
    usable = ((feet[..., 2] >= 2.8) & ((sources[:, :, 10:12, None] & 2) != 0)
              & (distance(feet[..., :2], fused[:, :, 10:12, None]) < 120))
    sole = np.where(usable[..., None], feet[..., :2], np.nan)
    rise, events = jump_cues(sole)
    wrist = fused[hands['frame'], :, 4:6]
    hands_ok = hands['accepted'] & (distance(hands['pixels'][..., 0, :], wrist) <= 28)
    mirror = whole['mirror']
    mirror_ok = (mirror[..., 2] >= 3) & (mirror[..., 0] > 10) & (mirror[..., 0] < 390)
    mirror_ok &= (mirror_ok[:, [5, 6, 11, 12]].sum(-1) >= 2)[:, None]
    save(DEST/'observations60.npz', source=source, actors=ACTORS, joints=JOINTS,
         xy=fused, sources=sources, flow_joints=flow['joints'], flow_ok=flow_ok,
         foot_xy=sole, foot_rise_px=rise, hand_frame=hands['frame'], hands_ok=hands_ok,
         mirror_frame=whole['mirror_frame'], mirror_ok=mirror_ok)
    report = dict(source_sha256=source, frames=len(fused), rtmw_person_frames=int(whole['valid'].sum()),
                  mp_pose_accepted=int(body['accepted'].sum()), mp_pose_frames=len(body['frame']),
                  hands_accepted=int(hands['accepted'].sum()), hand_frames=len(hands['frame']),
                  hands_confirmed=int(hands_ok.sum()), sam_frames=len(dense['frame']),
                  sam_person_frames=int(dense['valid'].sum()),
                  flow_measured=int(np.isfinite(flow['delta'][..., 0]).sum()),
                  flow_confirmed=int(flow_ok.sum()),
                  mirror_usable_frames=int(mirror_ok.any(-1).sum()),
                  mirror_ankle_frames=int(mirror_ok[:, 15:17].any(-1).sum()),
                  jump_candidates=events, ranges_px={})
    for index, label in enumerate(('shoulder', 'elbow', 'wrist', 'hip', 'knee', 'ankle')):
        accepted = sources[:, :, 2*index:2*index+2] > 0
        report[label+'_multi_source_pct'] = round(100*float(accepted.mean()), 2)
    for start, actor, side in [(27.1, 2, 1), (88.2, 0, 0), (93.4, 0, 0), (109.7, 2, 0), (174.5, 1, 1)]:
        first = round(start*60)
        section = slice(first, first+60)
        ranges = {}
        for label, signal in [('rtmpose', reference[section, actor, 15+side, 0]),
                              ('rtmw', whole['points'][section, actor, 15+side, 0]),
                              ('consensus', fused[section, actor, 10+side, 0])]:
            valid = signal[np.isfinite(signal)]
            ranges[label] = round(float(np.ptp(valid)), 1) if len(valid) else None
        ranges['confirmed_frames'] = len(valid)
        report['ranges_px'][str(start)] = ranges
    (DEST / '采集统计.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
