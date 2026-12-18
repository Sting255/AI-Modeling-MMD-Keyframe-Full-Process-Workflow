"""独立验收原生 60 fps 骨骼轨迹。所有帧号均从零开始。"""

import argparse
import json
from itertools import combinations
from pathlib import Path

import numpy as np
from scipy.ndimage import median_filter
from scipy.spatial.transform import Rotation


BASE = Path(__file__).resolve().parents[1] / '制作'
DATA = BASE / '动作'
SIDES = ('.L', '.R')
JOINTS = [part + side for part in ('腕', 'ひじ', '手首', '足', 'ひざ', '足首') for side in SIDES]
LABELS = [side + part for part in '肩肘腕髋膝踝' for side in '左右']
GRIPS = ((2073, 2188), (11013, 11446))
FPS = 60


def norm(values):
    return np.linalg.norm(values, axis=-1)


def read(data, key, shape):
    values = np.asarray(data[key], dtype=float)
    if values.shape != shape or not np.isfinite(values).all():
        raise ValueError(f'{key} 应为有限数组 {shape}，实际 {values.shape}')
    return values


def stats(values):
    valid = values[np.isfinite(values)]
    if not valid.size:
        return {'n': 0}
    numbers = [valid.mean(), *np.percentile(valid, [50, 95, 99]), valid.max()]
    return dict(n=int(valid.size), **dict(zip(('mean', 'p50', 'p95', 'p99', 'max'),
                                              np.round(numbers, 5).tolist())))


def peaks(frames, traces, limit=10):
    if not traces:
        return []
    labels = list(traces)
    values = np.column_stack(list(traces.values()))
    values[~np.isfinite(values)] = -np.inf
    best = values.max(axis=1)
    result = []
    for index in np.argsort(-best):
        if best[index] <= 0:
            break
        frame = int(frames[index])
        if any(abs(frame - item['frame']) <= 5 for item in result):
            continue
        result.append(dict(frame=frame, index=int(index), seconds=round(frame / FPS, 4),
                           label=labels[values[index].argmax()], value=round(float(best[index]), 5)))
        if len(result) == limit:
            break
    return result


def angular(quat, segments):
    speed = np.full(len(quat), np.nan)
    spikes = np.full_like(speed, np.nan)
    for section in segments:
        local = quat[section]
        dot = np.abs((local[1:] * local[:-1]).sum(axis=1))
        step = np.degrees(2 * np.arccos(dot.clip(0, 1)))
        speed[section[1:]] = step * FPS
        if len(step) >= 5:
            baseline = median_filter(step, size=9, mode='reflect')
            bad = (step > 12) & (step > 2.5 * baseline + 5)
            spikes[section[1:][bad]] = step[bad] * FPS
    return speed, spikes


def fk(rig, root, scale, rotations, world=None):
    rest = {name: np.asarray(matrix) for name, matrix in rig['bones'].items()}
    points = {}
    if world is None:
        world = {}

    def chain(parent, names):
        for name in names:
            axis = rest[name][:3, :3]
            offset = rest[name][:3, 3]
            if parent is None:
                points[name] = scale * (root + offset)
                matrix = np.eye(3)
            else:
                matrix = world[parent]
                points[name] = points[parent] + scale * (matrix @ (offset - rest[parent][:3, 3]))
            if name in rotations:
                local = Rotation.from_quat(rotations[name][:, [1, 2, 3, 0]]).as_matrix()
                matrix = matrix @ axis @ local @ np.linalg.inv(axis)
            world[name] = matrix
            parent = name

    chain(None, ['全ての親', 'センター', 'グルーブ', '腰', '下半身'])
    chain('腰', ['上半身', '上半身1', '上半身2', '首', '頭'])
    for side in SIDES:
        chain('上半身2', [part + side for part in ('肩P', '肩', '肩C', '腕', '腕捩', 'ひじ', '手捩', '手首', '中指１')])
        chain('下半身', [part + side for part in ('腰キャンセル', '足', 'ひざ', '足首')])
        ankle = '足首' + side
        sole = np.asarray(rig['sole']) * ([1, 1, 1] if side == '.L' else [-1, 1, 1])
        delta = scale * (sole - rest[ankle][:3, 3])
        points['sole' + side] = points[ankle][:, None] + delta @ world[ankle].swapaxes(-1, -2)
    return points


def foot_metrics(sole, adjacent):
    height = sole[..., 2]
    minimum = height.min(axis=1)
    contact = minimum <= .008
    shared = (height <= minimum[:, None] + .005) & (height <= .008)
    shared = shared[1:] & shared[:-1]
    displacement = norm(np.diff(sole[..., :2], axis=0)) * 1000
    count = shared.sum(axis=1)
    valid = adjacent & (count > 0)
    slip = np.full(len(sole), np.nan)
    slip[1:][valid] = ((displacement * shared).sum(axis=1) / count.clip(1))[valid]
    depth = np.maximum(0, -minimum * 1000)
    return dict(接地帧=int(contact.sum()), 接地相邻对=int((adjacent & contact[1:] & contact[:-1]).sum()),
                滑移毫米每帧=stats(slip), 滑移超3毫米=int((slip > 3).sum()),
                穿地毫米=stats(depth), 穿地超2毫米=int((depth > 2).sum())), slip, depth


def body_samples(points):
    pelvis = (points['足.L'] + points['足.R']) / 2
    chest = (points['腕.L'] + points['腕.R']) / 2
    samples = {'头': (points['頭'] + [0, 0, .09], .09)}
    for index, weight in enumerate(np.linspace(0, 1, 5)):
        samples[f'躯干{index}'] = (pelvis + weight * (chest - pelvis), .115)
    for side in SIDES:
        for start, end, radius in [('腕', 'ひじ', .041), ('ひじ', '手首', .033),
                                   ('足', 'ひざ', .065), ('ひざ', '足首', .045)]:
            for index, weight in enumerate(np.linspace(0, 1, 6)):
                center = (1 - weight) * points[start + side] + weight * points[end + side]
                samples[f'{start}{side}-{index}'] = (center, radius)
    return samples


def collisions(first, second):
    left, right = body_samples(first), body_samples(second)
    centers = np.stack([point for point, radius in right.values()], axis=1)
    radii = np.array([radius for point, radius in right.values()])
    best = np.zeros(len(centers))
    parts = np.full(len(centers), '', dtype=object)
    for label, (point, radius) in left.items():
        overlap = radius + radii - norm(centers - point[:, None])
        depth = overlap.max(axis=1)
        update = depth > best
        if update.any():
            best[update] = depth[update]
            parts[update] = np.array([label + '/' + other for other in right])[overlap[update].argmax(axis=1)]
    return best * 1000, parts


def evaluate(data, rigs, reference):
    frames = data['frame']
    if (frames.ndim != 1 or not frames.size or frames.dtype.kind not in 'iu'
            or frames.min() < 0 or frames.max() >= len(reference)):
        raise ValueError('frame 必须是一维非空原片整数索引，且在观测范围内')
    frames = frames.astype(int)
    if np.any(np.diff(frames) <= 0):
        raise ValueError('frame 必须严格递增')
    adjacent = np.diff(frames) == 1
    segments = np.split(np.arange(len(frames)), np.flatnonzero(~adjacent) + 1)
    opening = frames < 204
    scales = read(data, 'scale', (3,))
    camera = read(data, 'camera', (3,))
    tilt = read(data, 'tilt', ()).item()
    focal = read(data, 'focal', ()).item()
    if focal <= 0 or scales.min() <= 0:
        raise ValueError('scale 和 focal 必须为正')
    view = Rotation.from_euler('x', tilt - np.pi / 2).as_matrix()
    report = dict(帧数=len(frames), 原片闭区间=[[int(frames[group[0]]), int(frames[group[-1]])] for group in segments],
                  说明=[
                      '60fps，frame 为原片帧，index 为紧凑帧，均从零开始。差分归到后一帧。每类峰值间隔至少6帧。',
                      '1920×1080，按 observations60.xy 有效点统计，遮挡及估计偏差会影响结果。',
                      '开场 [0,3.4) 秒。抖动用相邻位移和二阶差分，包含真实动作。',
                      '局部四元数最短弧，单帧角度>12°且>9步中位数×2.5+5°为尖峰，少于5步仅统计速度。',
                      '地面 z=0，镜像左脚底。相邻帧同一采样点均低于8mm且距各帧最低点≤5mm时平均水平位移。',
                      '牵手取34.55–36.46秒及183.55秒至结束，两侧中指１骨头起点目标重合。不同舞者固定半径采样球重叠>30mm仅供复查。'
                  ], 模型={}, 牵手={}, 碰撞候选={})
    traces = {key: {} for key in ('重投影px', '开场二阶差分mm', '局部尖峰度每秒', '接地滑移mm每帧', '穿地mm', '牵手偏差mm', '碰撞重叠mm')}
    actors = {}
    for actor, (name, rig) in enumerate(rigs.items()):
        root = read(data, name + '/root/p', (len(frames), 3))
        rotations, angles = {}, {}
        for key in data.keys():
            if not key.startswith(name + '/') or not key.endswith('/q'):
                continue
            bone = key[len(name) + 1:-2]
            quat = read(data, key, (len(frames), 4))
            magnitude = norm(quat)
            if magnitude.min() < 1e-8:
                raise ValueError(f'{key} 零四元数')
            rotations[bone] = quat / magnitude[:, None]
            speed, spikes = angular(rotations[bone], segments)
            angles[bone] = dict(度每秒=stats(speed), 开场度每秒=stats(speed[opening]),
                                尖峰原片帧=frames[np.isfinite(spikes)].tolist())
            if np.isfinite(spikes).any():
                traces['局部尖峰度每秒'][name + '/' + bone] = spikes
        if not rotations:
            raise ValueError(name + ' 无旋转轨迹')
        world = {}
        points = fk(rig, root, scales[actor], rotations, world)
        actors[name] = points
        joints = np.stack([points[bone] for bone in JOINTS], axis=1)
        xyz = (joints - camera) @ view
        if np.any(xyz[..., 2] <= 0):
            raise ValueError(name + ' 关节位于相机后方')
        pixels = xyz[..., :2] * focal / xyz[..., 2:] + [960, 540]
        error = norm(pixels - reference[frames, actor])
        step = np.diff(joints, axis=0) * 1000
        jitter = np.full_like(error, np.nan)
        valid = adjacent[1:] & adjacent[:-1] & opening[2:]
        jitter[2:][valid] = norm(np.diff(step, axis=0))[valid]
        held = adjacent & opening[1:]
        detail = dict(重投影px=stats(error), 有效率=float(np.isfinite(error).mean()),
                      开场位移mm每帧=stats(norm(step[held])), 开场二阶差分mm=stats(jitter),
                      开场位移px每帧=stats(norm(np.diff(pixels, axis=0)[held])),
                      关节={}, 局部角速度=angles, 足底={}, 未提供的主关节旋转=sorted(set(JOINTS) - rotations.keys()))
        report['模型'][name] = detail
        detail['世界转角'] = {}
        for bone in ('上半身2', '頭', '腕.L', '腕.R', '手首.L', '手首.R', '足首.L', '足首.R'):
            matrices = world[bone]
            if not adjacent.any():
                detail['世界转角'][bone] = dict(单帧度数={'n': 0}, 最大值帧=None)
                continue
            delta = matrices[1:] @ matrices[:-1].swapaxes(1, 2)
            degrees = np.degrees(Rotation.from_matrix(delta).magnitude())
            degrees[~adjacent] = np.nan
            detail['世界转角'][bone] = dict(单帧度数=stats(degrees), 最大值帧=int(frames[1:][np.nanargmax(degrees)]))
        for index, label in enumerate(LABELS):
            detail['关节'][label] = dict(重投影px=stats(error[:, index]), 开场二阶差分mm=stats(jitter[:, index]))
            traces['重投影px'][name + '/' + label] = error[:, index]
            traces['开场二阶差分mm'][name + '/' + label] = jitter[:, index]
        for side in SIDES:
            detail['足底'][side], slip, depth = foot_metrics(points.pop('sole' + side), adjacent)
            traces['接地滑移mm每帧'][name + side] = slip
            traces['穿地mm'][name + side] = depth

    names = list(actors)
    for left, right in zip(names, names[1:]):
        label = left + '.L/' + right + '.R'
        error = norm(actors[right]['中指１.R'] - actors[left]['中指１.L']) * 1000
        for start, stop in GRIPS:
            mask = (frames >= start) & (frames < stop)
            report['牵手'][f'{label}@{start}-{stop-1}'] = dict(接触误差mm=stats(error[mask]))
            traces['牵手偏差mm'][f'{label}@{start}'] = np.where(mask, error, np.nan)
    for left, right in combinations(names, 2):
        label = left + '/' + right
        depth, parts = collisions(actors[left], actors[right])
        candidate = np.where(depth > 30, depth, np.nan)
        events = peaks(frames, {label: candidate})
        for event in events:
            event['部位'] = parts[event['index']]
        report['碰撞候选'][label] = dict(原片帧=frames[depth > 30].tolist(), 峰值=events)
        traces['碰撞重叠mm'][label] = candidate
    report['重点帧'] = {key: peaks(frames, values) for key, values in traces.items()}
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--full', action='store_true', help='验收全曲，默认试拍')
    parser.add_argument('--work-dir', type=Path)
    args = parser.parse_args()
    directory = args.work_dir or BASE / '原生60帧' / ('全曲' if args.full else '试拍')
    path = directory / 'motion.npz'
    if not path.is_file():
        parser.error(f'缺少 {path}')
    rigs = json.loads((DATA / 'dance_rig.json').read_text('utf8'))
    with np.load(DATA / '原片多源动捕' / 'observations60.npz') as obs, np.load(path) as data:
        if len(rigs) != 3 or obs['actors'].tolist() != list('CBW') or obs['joints'].tolist() != list(range(5, 17)):
            raise ValueError('模型或观测顺序不符')
        report = evaluate(data, rigs, obs['xy'])
    output = directory / '骨骼验收.json'
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf8')
    print(output, report['帧数'], '帧')
    for key, events in report['重点帧'].items():
        print(key, '  '.join(f"原片{item['frame']}(紧凑{item['index']}) {item['label']} {item['value']:.3f}"
                             for item in events[:3]) or '无峰值')


if __name__ == '__main__':
    main()
