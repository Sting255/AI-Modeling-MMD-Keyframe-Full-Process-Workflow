import json
import sys
from pathlib import Path

import numpy as np


BASE = Path(__file__).resolve().parents[1] / '制作' / '动作'
WINDOWS = [(741, 780), (1375, 1425), (3478, 3511), (3980, 4023)]
FPS = 60
CONTACT = .00525 + .012
SLIDE = .32


def interpolate(values, cubic=False):
    result = np.repeat(values.astype(float), 2, axis=0)
    result[1:-1:2] = (result[:-2:2] + result[2::2]) * .5
    if cubic:
        padded = np.pad(values,((1,1),(0,0)),mode='edge')
        result[1:-1:2] = (9*(padded[1:-2]+padded[2:-1])-padded[:-3]-padded[3:])/16
    return result


def evaluate(data, name, rig, cubic=False):
    bones = {bone: np.array(value) for bone, value in rig['bones'].items()}
    angles = {}

    def rotation(bone):
        samples = data[f'{name}/{bone}/q'].astype(float)
        quats = interpolate(samples,cubic)
        lengths = np.linalg.norm(quats, axis=1)
        if not np.isfinite(lengths).all() or lengths.min() < .1:
            raise ValueError(f'{name} {bone} invalid quaternion or sign discontinuity')
        quats /= lengths[:, None]
        cosine = np.abs((quats[2::2] * quats[:-2:2]).sum(axis=1))
        angles[bone] = np.degrees(2 * np.arccos(cosine.clip(0, 1)))
        scalar, lateral, depth, height = quats.T
        zero = np.zeros_like(height)
        skew = np.stack([zero, -height, depth, height, zero, -lateral, -depth, lateral, zero], axis=1).reshape(-1, 3, 3)
        rest = bones[bone][:3, :3]
        return rest @ (np.eye(3) + 2 * (scalar[:, None, None] * skew + skew @ skew)) @ rest.T

    origin = interpolate(data[name + '/root/p'],cubic) + bones['下半身'][:3, 3]
    if not np.isfinite(origin).all() or len(origin) != 11446:
        raise ValueError(name)
    pelvis = rotation('下半身')
    heights, speeds, ankles = [], [], {}
    for side, mirror in (('.L', 1), ('.R', -1)):
        parent, position, world = '下半身', origin, pelvis
        for part in ('足', 'ひざ', '足首'):
            child = part + side
            position = position + world @ (bones[child][:3, 3] - bones[parent][:3, 3])
            world = world @ rotation(child)
            parent = child
        ankles[parent] = position
        profile = np.asarray(rig['sole']) * [mirror, 1, 1] - bones[parent][:3, 3]
        points = profile @ world.swapaxes(1, 2) + position[:, None]
        height = points[:, :, 2]
        heights.append(height.min(axis=1))
        index = np.maximum(height[:-1], height[1:]).argmin(axis=1)
        frames = np.arange(len(index))
        delta = points[frames+1, index] - points[frames, index]
        speed = np.linalg.norm(delta[:, :2], axis=1) * FPS
        touching = np.maximum(height[frames, index], height[frames+1, index]) <= CONTACT
        speeds.append(np.where(touching, speed, np.nan))
    return np.stack(heights, axis=1), np.stack(speeds, axis=1), ankles, angles


def summarize(speed):
    valid = speed[np.isfinite(speed)]
    both = (speed > SLIDE).all(axis=-1)
    return {
        '人次帧间隔': both.size,
        '持续接触脚次': valid.size,
        '贴地速度P90_m_s': round(float(np.percentile(valid, 90)), 4) if valid.size else None,
        '单脚滑移脚次': int((valid > SLIDE).sum()),
        '双脚同时滑移人次': int(both.sum()),
        '无持续支撑人次': int(np.isnan(speed).all(axis=-1).sum()),
    }


def measure(version, rigs):
    actors, combined = {}, []
    with np.load(BASE / version / 'dance_motion.npz') as data:
        for actor, (name, rig) in enumerate(rigs.items()):
            heights, speed, ankles, angles = evaluate(data, name, rig,version in ('第五版','第六版','第七版','第八版','第九版','第十版','第十一版','第十二版','第十三版','第十四版','第十五版','第十六版','第十七版'))
            if version in ('第六版','第七版','第八版','第九版','第十版','第十一版','第十二版','第十三版','第十四版','第十五版','第十六版','第十七版'):
                scale = json.loads((BASE/version/'stage.json').read_text(encoding='utf8'))['scale'][actor]
                heights *= scale
                speed *= scale
            combined.append(speed)
            lowest, side = np.unravel_index(heights.argmin(), heights.shape)
            bone = max(angles, key=lambda key: angles[key].max())
            stats = {
                **summarize(speed),
                '最低鞋底高度_mm': round(float(heights.min()) * 1000, 3),
                '最低点': [int(lowest)+1, ('左', '右')[side]],
                '低于零平面脚次': int((heights < 0).sum()),
                '最大局部转角_度': round(float(angles[bone].max()), 2),
                '最大转角骨骼和起始帧': [bone, int(angles[bone].argmax())*2+1],
                '单步转角超过30度的起始帧': {
                    key: (np.flatnonzero(values > 30)*2+1).tolist() for key, values in angles.items() if values.max() > 30
                },
            }
            samples = BASE / version / 'dance_samples.npz'
            if samples.exists():
                with np.load(samples) as check:
                    errors = []
                    for key, positions in ankles.items():
                        truth = check['points'][:, actor, check['names'].tolist().index(key)]
                        errors.append(np.linalg.norm(positions[(check['frames']-1)*2] - truth, axis=1))
                    stats['与Blender脚踝抽样最大误差_m'] = float(np.max(errors))
                    if np.max(errors) > .001:
                        raise ValueError(f'{name} FK mismatch {np.max(errors)}')
            actors[name] = stats
    all_speeds = np.stack(combined, axis=1)
    sections = [all_speeds[2*start:2*stop] for start, stop in WINDOWS]
    return {'全曲': summarize(all_speeds), '四段合计': summarize(np.concatenate(sections)),
            '换位': {f'{start}–{stop}': summarize(part) for (start, stop), part in zip(WINDOWS, sections)},
            '分角色': actors}


def main():
    rigs = json.loads((BASE / 'dance_rig.json').read_text(encoding='utf8'))
    report = {
        '方法': '用 30 fps 骨骼关键帧插值并归一化四元数，按 60 fps 重建 11446 帧。第五版起采用与工程一致的四点插值，第六版起应用舞台缩放。右鞋沿用镜像左鞋轮廓，鞋底采用刚性近似。',
        '阈值': '每对相邻帧取两帧中较高高度最低的同一鞋底顶点，两帧均在 17.25 mm 以内计为接触，水平速度超过 0.32 m/s 计为滑移。双脚同时滑移按角色逐间隔统计。',
        '帧号': '换位窗以 30 fps 零起算，统计窗内完整间隔。其余帧号为 Blender 60 fps 一起算。转角统计下半身、双侧大腿、膝盖与脚踝的相邻 30 fps 关键帧。',
    }
    versions = ('第十二版', '第十三版') if '--v13' in sys.argv else ('第二版', '第三版')
    if '--v14' in sys.argv:
        versions = ('第十三版', '第十四版')
    if '--v15' in sys.argv:
        versions = ('第十四版', '第十五版')
    if '--v16' in sys.argv:
        versions = ('第十五版', '第十六版')
    if '--v17' in sys.argv:
        versions = ('第十六版', '第十七版')
    for version in versions:
        report[version] = measure(version, rigs)
        print(version, report[version]['全曲'], report[version]['四段合计'])
    (BASE / versions[-1] / '步态对比.json').write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf8')


if __name__ == '__main__':
    main()
