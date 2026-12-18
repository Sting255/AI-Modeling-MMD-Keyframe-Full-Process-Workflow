import argparse
import json
import re
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.spatial.transform import Rotation


ROOT = Path(__file__).resolve().parents[1] / '制作' / '动作'
OUTPUT = ROOT / '第九版' / '肢体对照.json'
FPS = 30
PARTS = {'上臂': '腕', '肘': 'ひじ', '腕': '手首', '膝': 'ひざ', '踝': '足首'}
LABELS = [side + part for side in ('左', '右') for part in PARTS] + ['头']
FIELDS = ('jerk_P99', 'jerk峰值', '加速度_P99', '加速度峰值', '幅度_P95', '速度_P95')


def reconstruct(clips, actor, model):
    bones = {key: np.asarray(value) for key, value in model['bones'].items()}
    root = clips[actor + '/root/p'].astype(float)
    if root.shape != (5723, 3) or not np.isfinite(root).all():
        raise ValueError(f'{actor} 根轨迹异常，预期 5723 帧')
    positions = {}
    rotations = {}

    def chain(parent, names):
        for bone in names:
            rest = bones[bone]
            if parent is None:
                positions[bone] = root + rest[:3, 3]
                world = np.eye(3)
            else:
                world = rotations[parent]
                positions[bone] = positions[parent] + world @ (rest[:3, 3] - bones[parent][:3, 3])
            key = f'{actor}/{bone}/q'
            quat = clips[key]
            if quat.shape != (len(root), 4) or not np.isfinite(quat).all():
                raise ValueError(f'{key} 四元数轨迹异常')
            basis = rest[:3, :3]
            local = Rotation.from_quat(quat[:, [1, 2, 3, 0]]).as_matrix()
            rotations[bone] = world @ basis @ local @ basis.T
            parent = bone

    chain(None, ['上半身', '上半身1', '上半身2', '首', '頭'])
    chain(None, ['下半身'])
    for suffix in ('.L', '.R'):
        chain('上半身2', [bone + suffix for bone in ('肩', '腕', 'ひじ', '手捩', '手首')])
        chain('下半身', [bone + suffix for bone in ('足', 'ひざ', '足首')])
    return positions


def load(version, rigs):
    actors = []
    with np.load(ROOT / version / 'dance_motion.npz') as clips:
        for actor, model in rigs.items():
            positions = reconstruct(clips, actor, model)
            tracks = []
            for suffix in ('.L', '.R'):
                for part, bone in PARTS.items():
                    point = positions[bone + suffix]
                    if part == '上臂':
                        point = (point + positions['ひじ' + suffix]) / 2
                    tracks.append(point)
            actors.append(np.stack(tracks + [positions['頭']], axis=1))
    return np.stack(actors, axis=1)


def norm(values):
    return np.linalg.norm(values, axis=-1)


def measure(points):
    velocity = np.diff(points, axis=0) * FPS
    acceleration = np.diff(velocity, axis=0) * FPS
    jerk = np.diff(acceleration, axis=0) * FPS
    reach = np.zeros(velocity[5:-5].shape[:-1])
    for shift in range(6):
        reach = np.maximum(reach, norm(points[6 + shift:len(points) - 5 + shift]
                                        - points[5 - shift:len(points) - 6 - shift]))
    return np.stack([norm(jerk)[4:-4], norm(acceleration)[4:-5],
                     reach * 100, norm(velocity)[5:-5]], axis=-1)


def segments(reference):
    smooth = gaussian_filter1d(reference, 2, axis=0)
    pace = norm(np.diff(smooth, axis=0))[5:-5]
    low, high = np.percentile(pace, [40, 80], axis=0)
    return {'全段': np.ones_like(pace, dtype=bool), '慢段': pace <= low,
            '快速发力': pace >= high}


def summarize(samples):
    jerk, accel, reach, speed = samples.T
    return np.array([np.percentile(jerk, 99), jerk.max(), np.percentile(accel, 99),
                     accel.max(), np.percentile(reach, 95), np.percentile(speed, 95)])


def compare(before, after, masks):
    result = {}
    for title, mask in masks.items():
        baseline = summarize(before[mask])
        row = {'八': baseline.round(4).tolist()}
        if after is not None:
            current = summarize(after[mask])
            row['九'] = current.round(4).tolist()
            row['九/八%'] = [round(float(new / old * 100), 2) if old else None
                           for old, new in zip(baseline, current)]
        result[title] = row
    return result


def peaks(values, masks, names):
    result = {}
    for column, label in enumerate(('jerk', '加速度')):
        data = values[..., column]
        frame, actor, joint = np.unravel_index(data.argmax(), data.shape)
        result[label] = {
            '人物': names[actor], '位置': LABELS[joint],
            '秒': round((float(frame) + (5.5 if column == 0 else 5)) / FPS, 3),
            '分段': next((title for title in ('慢段', '快速发力')
                        if masks[title][frame, actor, joint]), '中段'),
        }
    return result


def main():
    parser = argparse.ArgumentParser(description='第八版与第九版肢体世界轨迹对照')
    parser.add_argument('--baseline', action='store_true', help='仅调试第八版，不覆盖正式对照')
    args = parser.parse_args()
    rigs = json.loads((ROOT / 'dance_rig.json').read_text(encoding='utf8'))
    names = [name.removesuffix('皮肤_arm') for name in rigs]
    if len(names) != 3:
        raise ValueError('需要三人骨架')
    if not args.baseline and not (OUTPUT.parent / 'dance_motion.npz').is_file():
        parser.error('尚无第九版 dance_motion.npz，可用 --baseline 调试第八版')
    reference = load('第八版', rigs)
    masks = segments(reference)
    before = measure(reference)
    after = None if args.baseline else measure(load('第九版', rigs))
    report = {
        '状态': '仅第八版基线，待第九版' if args.baseline else '第九版对照第八版',
        '列': FIELDS,
        '说明': [
            '30 fps，世界坐标，含走位。上臂取肩端与肘中点，头和其余关节取骨骼起点。',
            '原轨迹三阶、二阶、一阶差分取模，单位 m/s³、m/s²、m/s。幅度为中心前后对称间隔1至11帧的最大位移(cm)。',
            '两版共用第八版各人各点的高斯平滑位置(σ=2帧)差分速度分段，慢段≤P40，快速发力≥P80。全段含中段。',
            '以速度区间中点分段，加速度取左端。首尾各去5个速度区间。按选中点帧合并统计。',
            '九/八% 为同列比值，100表示不变。前四列看突跳，后两列看动作保留。'
        ],
        '三人': compare(before, after, masks),
        '峰值定位': {'八': peaks(before, masks, names)},
        '分人': {}, '分部位': {},
    }
    if after is not None:
        report['峰值定位']['九'] = peaks(after, masks, names)
    for group, labels in [('分人', names), ('分部位', [*PARTS, '头'])]:
        for index, label in enumerate(labels):
            selection = (slice(None), index) if group == '分人' else (
                slice(None), slice(None), [key.endswith(label) for key in LABELS])
            selected = {title: mask[selection] for title, mask in masks.items()}
            report[group][label] = compare(before[selection], None if after is None else after[selection], selected)
    print(report['状态'], *FIELDS)
    for title, row in report['三人'].items():
        print(title, row)
    if args.baseline and OUTPUT.exists() and '九' in json.loads(OUTPUT.read_text(encoding='utf8'))['三人']['全段']:
        return
    text = json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2)
    text = re.sub(r'\[\s+[\d.,\snull-]+\]', lambda match: json.dumps(json.loads(match[0])), text)
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text(text + '\n', encoding='utf8')


if __name__ == '__main__':
    main()
