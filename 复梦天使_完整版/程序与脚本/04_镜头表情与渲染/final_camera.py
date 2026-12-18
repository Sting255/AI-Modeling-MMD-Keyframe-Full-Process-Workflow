import argparse
import csv
import json
from pathlib import Path
import struct
import sys
import zipfile

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / '制作/原生60帧'
OUT = BASE / '最终交付/镜头'
COUNT = 11446
SHOTS = [
    (0, '全', 21, 233, .91, 1),
    (840, '中', 396, 486, .94, 1),
    (977, 'B', 487, 506, .93, 1),
    (1109, '全', 527, 763, 1, .93),
    (1680, '全', None, None, .97, .97),
    (2220, '中', 396, 486, .95, 1),
    (2408, 'C', 507, 526, .94, 1),
    (2540, '全', 233, 395, .93, 1),
    (3077, 'A', 487, 506, .96, 1),
    (3209, '全', 527, 821, 1, .92),
    (3840, '中', 821, 983, .94, 1),
    (4260, '全', 983, 1114, .97, 1),
    (4980, '中', 527, 730, .95, 1),
    (5387, 'C', 507, 526, .93, 1),
    (5519, '全', 21, 231, .94, 1),
    (5962, 'B', 487, 506, 1, .94),
    (6094, '中', 1312, 1521, 1, .91),
    (6540, '锁', None, None, 1, 1),
    (7260, '全', 21, 72, .97, 1),
    (7364, 'C', 507, 526, .94, 1),
    (7496, '全', 527, 763, 1, .92),
    (7980, '中', 1312, 1485, .93, 1),
    (8327, 'A', 487, 506, .94, 1),
    (8459, '全', 21, 395, .91, 1),
    (9540, '全', None, None, .96, .96),
    (10020, '中', 527, 805, .94, 1),
    (10576, 'C', 507, 526, .95, 1),
    (10708, '全', 1312, 1521, 1, .91),
]


def read_vmd():
    with zipfile.ZipFile(ROOT / 'ReDreaming Angel camera.zip') as archive:
        raw = archive.read(next(name for name in archive.namelist() if '三人' in name))
    assert struct.unpack_from('<III', raw, 50) == (0, 0, 739)
    records = sorted(struct.iter_unpack('<I7f24BIB', raw[62:62+739*61]))
    keys = np.array(records)
    assert np.all(np.diff(keys[:, 0]) > 0)
    return keys


def movement(keys, first, last, phase):
    if first is None:
        return phase * 0
    time = first + (last-first)*phase
    index = np.searchsorted(keys[:, 0], time).clip(1, len(keys)-1)
    before, after = keys[index-1], keys[index]
    fraction = (time-before[:, 0])/(after[:, 0]-before[:, 0])
    start_x, end_x, start_y, end_y = after[:, 8:32].reshape(-1, 6, 4).transpose(2, 0, 1)/127
    fraction = np.broadcast_to(fraction[:, None], start_x.shape)
    low, high = np.zeros_like(fraction), np.ones_like(fraction)
    for _ in range(20):
        param = (low+high)/2
        position = 3*param*(1-param)*((1-param)*start_x+param*end_x)+param**3
        low = np.where(position < fraction, param, low)
        high = np.where(position >= fraction, param, high)
    weight = 3*param*(1-param)*((1-param)*start_y+param*end_y)+param**3
    channels = [2, 3, 4, 6, 1, 32]
    values = before[:, channels]+weight*(after[:, channels]-before[:, channels])
    horizontal, vertical, depth, yaw, radius, angle = values.T
    travel = np.column_stack([horizontal, vertical, depth, yaw*12, radius, angle*2])
    arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(travel, axis=0), axis=1))]
    return arc/arc[-1] if arc[-1] > .01 else phase


def geometry(data):
    from native_metrics import DATA, fk

    rigs = json.loads((DATA/'dance_rig.json').read_text('utf8'))
    actors = []
    for index, (name, rig) in enumerate(rigs.items()):
        rotations = {key.split('/')[1]: data[key] for key in data.files
                     if key.startswith(name+'/') and key.endswith('/q')}
        points = fk(rig, data[name+'/root/p'], data['scale'][index], rotations)
        head = points['頭']
        upper = [head+[0, 0, .39], head+[.19, 0, .15], head+[-.19, 0, .15]]
        lower = []
        for side in ('.L', '.R'):
            hand = points['中指１'+side]
            upper.extend([hand+[0, 0, .12], hand+[.12, 0, 0], hand+[-.12, 0, 0],
                          points['ひじ'+side], points['腕'+side]])
            lower.extend([points['ひざ'+side], points['足首'+side]])
            lower.extend(points['sole'+side].transpose(1, 0, 2))
        actors.append((np.stack(upper, 1), np.stack(lower, 1), head))
    return actors


def design(source):
    from scipy.ndimage import gaussian_filter1d

    keys = read_vmd()
    data = np.load(source)
    assert np.array_equal(data['frame'], np.arange(COUNT))
    eye = data['camera']
    tilt = float(data['tilt'])
    focal = float(data['focal'])
    def project(points):
        right, depth, height = np.moveaxis(points-eye, -1, 0)
        depth_ray = depth*np.cos(tilt)+height*np.sin(tilt)
        return np.stack([right/depth_ray, (height*np.cos(tilt)-depth*np.sin(tilt))/depth_ray], -1)

    actors = geometry(data)
    upper = project(np.concatenate([actor[0] for actor in actors], 1))
    full = np.concatenate([upper, project(np.concatenate([actor[1] for actor in actors], 1))], 1)
    path = np.empty((COUNT, 3))
    margins = np.empty((COUNT, 4))
    rows = []
    for shot, (start, kind, first, last, wide, tight) in enumerate(SHOTS):
        end = SHOTS[shot+1][0] if shot+1 < len(SHOTS) else COUNT
        span = slice(start, end)
        phase = np.linspace(0, 1, end-start)
        if start == 0:
            phase = ((phase-.06)/.94).clip(0, 1)
        if end == COUNT:
            phase = (phase/.83).clip(0, 1)
        ease = phase**2*(3-2*phase)
        curve = movement(keys, first, last, ease)
        zoom = wide+(tight-wide)*(.55*ease+.45*gaussian_filter1d(curve, 12))
        if kind in 'ABC':
            actor = actors['ABC'.index(kind)]
            head = actor[2][span]
            selected = [head+[0, 0, .39], head-[0, 0, .13], head+[.21, 0, 0], head-[.21, 0, 0]]
            if kind == 'A' or start == 7364:
                for hand in (actor[0][span, 3], actor[0][span, 8]):
                    selected.append(np.where((hand[:, 2] > head[:, 2])[:, None], hand, head))
            bounds = project(np.stack(selected, 1))
            center = gaussian_filter1d(project(head+[0, 0, .065]), 17, axis=0)
            limit = 9800
        elif kind == '中':
            bounds = upper[span]
            center = (bounds.max((0, 1))+bounds.min((0, 1)))/2
            center[1] = bounds[:, :, 1].max()-.105
            limit = 3600
        else:
            bounds = full[span]
            center = (bounds.max((0, 1))+bounds.min((0, 1)))/2
            limit = 3150
        if kind == '锁':
            center = np.zeros(2)
            limit = focal
        relative = bounds-np.asarray(center).reshape(-1, 1, 2)
        extent = abs(relative).max((0, 1))
        scale = min(limit, 850/extent[0], 472/extent[1])
        if kind == '锁':
            scale = focal
        lens = scale*zoom
        path[span, 0] = lens*36/1920
        path[span, 1:] = center*lens[:, None]/1920
        projected = relative*lens[:, None, None]
        margins[span] = np.column_stack([projected.min(1)+[960, 540], [960, 540]-projected.max(1)])
        rows.append([start, end, kind, first, last, round(lens.min(), 2), round(lens.max(), 2),
                     *margins[span].min(0).round(1)])
        print(start, kind, *map(float, rows[-1][5:]))
    np.savez(OUT/'camera.npz', eye=eye, tilt=tilt, path=path, cuts=[shot[0] for shot in SHOTS])
    with (OUT/'镜头表.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['起帧0基','结束不含','景别','VMD入','VMD出','最短焦距px','最长焦距px','左','下','右','上'])
        writer.writerows(rows)
    np.savetxt(OUT/'逐帧构图.csv', margins, fmt='%.2f', delimiter=',', header='left,bottom,right,top')


def bake(target, replace):
    import bpy
    if (target.exists() and not replace) or target.resolve().parent != OUT.resolve() or target.resolve() == Path(bpy.data.filepath).resolve():
        raise ValueError('请指定镜头目录下未使用的文件名')
    data = np.load(OUT/'camera.npz')
    scene = bpy.context.scene
    assert scene.frame_start == 1 and scene.frame_end == COUNT
    for marker in scene.timeline_markers:
        if marker.camera:
            marker.camera = None
    camera = bpy.data.objects.new('正面演出', bpy.data.cameras.new('正面演出'))
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera.location = data['eye']
    camera.rotation_euler = (np.pi/2+float(data['tilt']), 0, 0)
    camera.data.sensor_fit = 'HORIZONTAL'
    camera.data.sensor_width = 36
    camera['credit'] = '镜头参考 千月其一 · 本机非商用 · 禁止二次配布'
    for column, channel in enumerate(('lens', 'shift_x', 'shift_y')):
        camera.data.keyframe_insert(data_path=channel, frame=1)
        animation = camera.data.animation_data
        bag = animation.action.layers[0].strips[0].channelbag(animation.action_slot)
        curve = bag.fcurves.find(channel)
        curve.keyframe_points.add(COUNT-1)
        curve.keyframe_points.foreach_set('co', np.column_stack([np.arange(1, COUNT+1), data['path'][:, column]]).ravel())
        for point in curve.keyframe_points:
            point.interpolation = 'CONSTANT'
        curve.update()
    scene.frame_set(1)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(target), copy=True, relative_remap=True)


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    parser = argparse.ArgumentParser()
    if 'bpy' in sys.modules:
        parser.add_argument('--save', default='镜头.blend')
        parser.add_argument('--replace', action='store_true')
        options = parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
        bake(OUT/options.save, options.replace)
    else:
        parser.add_argument('--motion', type=Path, default=BASE/'运镜版/全曲/motion.npz')
        design(parser.parse_args().motion)
