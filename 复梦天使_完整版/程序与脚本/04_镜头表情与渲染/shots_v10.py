"""第十版导演机位。第九版工程或 -- --test 仅在内存中生成并核验。"""
import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix


FOLDER = Path(__file__).resolve().parents[1] / '制作'
FULL, MEDIUM = '全身', '中景'
LEFT, CENTER, RIGHT = range(3)
ASPECT = 16 / 9
GATE = 36 / ASPECT
STEADY_BARS = {20, 22, 36, 65, 67, 77, 93}
GROUP_BARS = {
    13: '左右踏步', 15: '比心交接', 27: '纵深换步', 29: '三角伸腿',
    34: '三人挥臂', 36: '连续弹跳', 38: '落地换步', 45: '踏步举手',
    40: '侧身提膝', 47: '并步合掌',
    51: '错位托手', 55: '并排呼应', 57: '飞吻踏拍', 59: '齐挥双臂',
    73: '阶梯列阵', 83: '双翼换步', 95: '跳步收腕', 97: '三色合拍',
    101: '侧身弹跳', 103: '展臂换位', 113: '三人合拍',
}
SCORE = [
    (1, FULL, '星光入场', -18, 3, 12, 2, 36, 3.85, 2.48),
    (5, MEDIUM, '小小招呼', 9, -5, -3, 3, 48, 2.05, 1.65),
    (7, FULL, '展开双翼', -9, 6, 5, -3, 39, 2.42, 2.83),
    (9, FULL, '向前跑来', 4, -3, 8, 0, 45, 2.88, 2.30),
    (11, CENTER, '第一次眨眼', -7, 5, 4, 0, 67, 1.30, .89),
    (13, MEDIUM, '左右呼应', -12, 7, 1, 5, 50, 1.78, 1.54),
    (15, MEDIUM, '比心', 7, -3, 4, -2, 56, 1.63, 1.33),
    (16, FULL, '交叉接力', 5, -8, 5, 12, 44, 2.36, 2.69),
    (18, LEFT, '甜蜜领唱', -8, 6, 1, 5, 62, 1.20, .94),
    (20, FULL, '蓄力齐跳', 8, -4, 3, -4, 38, 2.34, 2.70),
    (22, FULL, '落地牵手', -6, 5, 8, 1, 52, 2.71, 2.30),
    (25, FULL, '绕场换位', 12, -13, 13, 6, 40, 2.84, 2.40),
    (27, RIGHT, '轻声独白', 10, -5, 4, -1, 70, 1.40, .93),
    (29, MEDIUM, '三角合奏', -9, 8, -2, 6, 51, 1.50, 1.91),
    (30, FULL, '穿花', -8, 12, 9, 15, 43, 2.53, 2.88),
    (32, FULL, '再聚首', 10, -5, -4, 2, 39, 2.64, 2.31),
    (34, CENTER, '贴近耳语', 7, -6, 4, 0, 69, 1.18, .88),
    (36, MEDIUM, '挥手回声', -11, 6, 1, 5, 53, 1.45, 1.84),
    (38, LEFT, '左翼问候', -16, -4, 4, 1, 71, 1.27, .98),
    (40, RIGHT, '右翼应答', 15, 4, 1, 5, 69, 1.05, 1.34),
    (42, FULL, '轻快踏步', 9, -10, 7, -3, 40, 2.65, 2.28),
    (45, MEDIUM, '三拍摇摆', -10, 9, -3, 4, 48, 1.94, 1.48),
    (47, CENTER, '心跳特写', -6, 6, 5, 1, 74, .91, 1.23),
    (49, FULL, '旋转换阵', 10, -9, 7, 14, 43, 2.49, 2.83),
    (51, LEFT, '托手', 6, -5, 1, 4, 62, 1.32, 1.03),
    (52, FULL, '星轨交换', -12, 9, 12, 6, 42, 2.80, 2.39),
    (55, MEDIUM, '对视', 8, -6, 5, -2, 55, 1.79, 1.44),
    (57, RIGHT, '右侧飞吻', 11, -2, 4, 0, 69, 1.35, .98),
    (59, CENTER, '正面接唱', -6, 6, 0, 4, 66, 1.10, 1.35),
    (61, LEFT, '左侧回应', -13, -1, 4, 0, 70, 1.32, .92),
    (63, FULL, '错身过渡', 7, -10, 5, 13, 42, 2.36, 2.88),
    (65, FULL, '并脚齐跳', -12, 2, 3, -2, 48, 2.82, 2.27),
    (67, FULL, '上前一步', 8, -6, 9, 1, 46, 2.64, 2.31),
    (69, LEFT, '许个愿吧', -8, 7, 3, -1, 66, 1.34, .90),
    (71, FULL, '起风', 6, -9, 0, 11, 37, 2.37, 3.08),
    (73, RIGHT, '副歌绽放', 12, -4, -2, 4, 63, 1.40, .95),
    (75, FULL, '阶梯汇合', -8, 9, 12, 7, 45, 2.84, 2.43),
    (77, FULL, '跃动横移', 11, -6, -3, 4, 38, 2.68, 2.33),
    (79, FULL, '镜像换位', -8, 8, 12, 6, 51, 2.42, 2.74),
    (81, CENTER, '间奏悄悄话', 6, -7, 5, 0, 72, 1.21, .89),
    (83, MEDIUM, '双翼展开', -11, 9, 1, 5, 47, 1.47, 1.91),
    (86, FULL, '交手穿行', 9, -10, 7, 15, 42, 2.42, 2.90),
    (89, LEFT, '闪亮左拍', -12, 0, 4, 0, 67, 1.28, .95),
    (91, RIGHT, '闪亮右拍', 12, 0, 0, 4, 67, 1.26, .98),
    (93, FULL, '小跳归队', 9, -8, 8, -3, 40, 2.74, 2.35),
    (95, CENTER, '笑容特写', -7, 5, 5, 0, 73, 1.28, .88),
    (97, MEDIUM, '三色合唱', 10, -10, -2, 4, 50, 1.53, 1.94),
    (99, FULL, '踏拍前推', -11, 8, 7, -3, 39, 2.78, 2.28),
    (101, RIGHT, '轻轻点头', 15, 3, 4, 0, 70, 1.28, .98),
    (103, MEDIUM, '排开双臂', -10, 8, 0, 6, 49, 1.63, 1.91),
    (105, FULL, '转身追光', 10, -8, 5, -3, 43, 2.66, 2.30),
    (107, FULL, '流星划过', -13, 10, 11, 4, 37, 2.45, 2.87),
    (109, LEFT, '第一颗星', -10, 1, 4, 1, 68, 1.29, .98),
    (110, RIGHT, '第二颗星', 10, -1, 4, 1, 68, 1.29, .98),
    (111, FULL, '一同转身', 8, -8, 4, -3, 39, 2.63, 2.32),
    (113, CENTER, '第三颗星', -7, 6, 1, 5, 71, 1.26, .90),
    (115, MEDIUM, '最后的心形', 9, -9, 5, -2, 51, 1.79, 1.49),
    (117, FULL, '并肩靠拢', -10, 6, -3, 6, 43, 2.78, 2.35),
    (119, FULL, '牵手谢幕', 5, -3, 5, 0, 54, 2.48, 2.27),
    (121, FULL, '鞠躬与星海', -6, 9, 1, 11, 36, 2.46, 4.18),
]


def group_shot(row):
    bar, mode, title, pan_in, pan_out, tilt_in, tilt_out, lens, height_in, height_out = row
    if bar not in GROUP_BARS:
        return row
    heights = (2.83, 2.34) if height_in > height_out else (2.34, 2.83)
    tilts = (12, 6) if bar in (27, 29, 51, 73, 83, 103) else (tilt_in, tilt_out)
    return (bar, FULL, GROUP_BARS[bar], pan_in, pan_out, *tilts, 46, *heights)


def channels(owner):
    animation = owner.animation_data
    if not animation or not animation.action:
        return {}
    bag = animation.action.layers[0].strips[0].channelbag(animation.action_slot)
    result = {}
    for curve in bag.fcurves:
        if not curve.mute:
            result.setdefault(curve.data_path, {})[curve.array_index] = curve
    return result


def sample(curves, default, frames):
    values = np.tile(np.array(default, dtype=float), (len(frames), 1))
    for axis, curve in curves.items():
        values[:, axis] = [curve.evaluate(frame) for frame in frames]
    return values


def skeleton(arm, frames):
    root = arm.parent
    offset = sample(channels(root)['location'], root.location, frames)
    curves = channels(arm)
    transforms = {None: (np.eye(3), offset)}

    def transform(bone):
        if bone not in transforms:
            rotation, translation = transform(bone.parent)
            basis = np.asarray(bone.bone.matrix_local)[:3, :3]
            head = np.asarray(bone.bone.head_local)
            position = rotation @ head + translation
            locations = curves.get(bone.path_from_id('location'))
            if locations:
                local = sample(locations, bone.location, frames)
                position += (rotation @ basis @ local[..., None])[..., 0]
            rotations = curves.get(bone.path_from_id('rotation_quaternion'))
            if rotations:
                quat = sample(rotations, bone.rotation_quaternion, frames)
                quat /= np.linalg.norm(quat, axis=1, keepdims=True)
                vector = quat[:, 1:, None]
                cross = np.cross(np.eye(3), vector.transpose(0, 2, 1))
                local = np.eye(3) + 2 * (vector @ vector.transpose(0, 2, 1) -
                        np.sum(vector**2, axis=1, keepdims=True) * np.eye(3) + quat[:, :1, None] * cross)
                rotation = rotation @ basis @ local @ basis.T
            transforms[bone] = rotation, position - rotation @ head
        return transforms[bone]

    names = ['頭', '首', '下半身'] + [part + side for part in
             ('腕', 'ひじ', '手首', '中指３', 'ひざ', '足首', 'つま先') for side in ('.L', '.R')]
    for side in ('L', 'R'):
        for segment in (25, 31):
            tip = f'Ctr_{side}_String_C_01_{segment}'
            names.append(tip if tip in arm.pose.bones else '下半身')
    world = np.asarray(root.parent.matrix_world) if root.parent else np.eye(4)
    points = []
    for name in names:
        bone = arm.pose.bones[name]
        rotation, translation = transform(bone)
        points.append((rotation @ np.asarray(bone.bone.head_local) + translation) @ world[:3, :3].T + world[:3, 3])
    return np.stack(points, axis=1)


def smooth(values, radius):
    weights = np.hanning(radius * 2 + 1)
    padded = np.pad(values, ((radius, radius), (0, 0)), mode='edge')
    return np.stack([np.convolve(column, weights / weights.sum(), 'valid') for column in padded.T], axis=1)


def axes(yaw, pitch):
    angle, elevation = np.radians(yaw), np.radians(pitch)
    right = np.stack((np.cos(angle), np.sin(angle), np.zeros_like(angle)), axis=1)
    forward = np.stack((-np.sin(angle) * np.cos(elevation), np.cos(angle) * np.cos(elevation),
                        -np.sin(elevation)), axis=1)
    return np.stack((right, np.cross(right, forward), -forward), axis=2)


def choose_view(heads, target, yaw, pitch, focus, distance, refine=False):
    best = np.inf
    pairs = [(first, second) for first in range(3) for second in range(3)
             if (first == focus and first != second) or (focus is None and first < second)]
    for shift in range(-18, 19, 2):
        basis = axes(yaw + shift, pitch)
        projected = (heads - target[:, None]) @ basis
        projected[:, :, :2] *= (distance[:, None] / (distance[:, None] - projected[:, :, 2]))[:, :, None]
        gaps = np.stack([projected[:, first] - projected[:, second] for first, second in pairs])
        separation = np.linalg.norm(gaps[:, :, :2], axis=2)
        penalty = np.maximum(.49 - separation, 0) ** 2
        if focus is not None:
            penalty *= np.where(gaps[:, :, 2] < 0, 3., .2)
            if refine:
                foreground = np.maximum(.76-separation,0)**2
                penalty += foreground*np.clip(-gaps[:,:,2]*4,0,1)
        cost = penalty.mean() + .13 * penalty.max() + .000022 * shift**2
        if cost < best:
            best, view = cost, basis
    return view


def compose(points, row, refine=False, steady=False):
    bar, mode, title, pan_in, pan_out, tilt_in, tilt_out, lens, height_in, height_out = row
    focus = mode if isinstance(mode, int) else None
    heads = points[:, :, 0]
    phase = np.linspace(0, 1, len(points))
    ease = .30 * phase + .70 * phase**2 * (3 - 2 * phase)
    height = height_in + (height_out - height_in) * ease
    if focus is None:
        target = smooth(heads.mean(axis=1), 65)
        target[:, 2] = 1.02 if mode == FULL else target[:, 2] - .24
        if bar == 121:
            target[:, 2] += .27 * ease
    else:
        target = smooth(heads[:, focus], 31)
        target[:, 2] -= .035 * height
    pan = pan_in + (pan_out - pan_in) * ease
    tilt = tilt_in + (tilt_out - tilt_in) * ease
    if steady:
        target[:] = target.mean(axis=0)
        pan.fill((pan_in + pan_out) * .25)
        tilt.fill(2.)
        height.fill((height_in + height_out) * .5)
    elif refine and mode == MEDIUM:
        pan += (ease-.5)*8*np.sign(pan_out-pan_in)
        tilt += 2.7*np.sin(phase*np.pi)
    if refine and not steady and bar in (20,65,93):
        tilt -= 4.5*np.sin(phase*np.pi)
    basis = choose_view(heads, target, pan, tilt, focus, height * lens / GATE, refine)
    if refine and mode == MEDIUM:
        lateral = (heads-target[:,None])@basis
        middle = (lateral[:,:,0].min(1)+lateral[:,:,0].max(1))*.5
        target += basis[:,:,0]*(middle.mean() if steady else smooth(middle[:,None],32))
    if focus is not None:
        lead = (.065 - .13 * ease) * np.sign(pan_out - pan_in)
        target += basis[:, :, 0] * lead[:, None]
    actors = points if focus is None else points[:, focus:focus + 1]
    local = (actors.reshape(len(points), -1, 3) - target[:, None]) @ basis
    padding = np.tile([.20, .13, .20, .09, .09, .09, .09, .07, .07, .055, .055,
                       .10, .10, .11, .11, .06, .06, .10, .14, .10, .14], actors.shape[1])
    top = padding.copy()
    top[::actors.shape[2]] = [.38, .34, .44] if focus is None else [.38, .34, .44][focus]
    horizontal = (abs(local[:, :, 0]) + padding) / (.46 * ASPECT)
    upper = (local[:, :, 1] + top) / .45
    extent = np.maximum(horizontal, upper)
    if mode == FULL:
        extent = np.maximum(extent, (-local[:, :, 1] + padding) / .45)
    elif focus is not None:
        extent[local[:, :, 1] < -.55] = 0
    minimum = (extent + local[:, :, 2] * GATE / lens).max(axis=1)
    extra = np.maximum(0, minimum - height)
    radius = 54 if focus is None else 39
    window = np.lib.stride_tricks.sliding_window_view(np.pad(extra, radius, mode='edge'), radius * 2 + 1)
    height += smooth(window.max(axis=1)[:, None], radius)[:, 0]
    if steady:
        height.fill(max(height.max(), minimum.max()))
    location = target + basis[:, :, 2] * (height * lens / GATE)[:, None]
    rotations = np.array([tuple(Matrix(matrix).to_quaternion()) for matrix in basis])
    rotations[1:] *= np.cumprod(np.sign((rotations[1:] * rotations[:-1]).sum(axis=1)))[:, None]
    return location, rotations, height


def camera_track(scene, name, lens, frames, location, rotations):
    camera = bpy.data.objects.new(name, bpy.data.cameras.new(name))
    scene.collection.objects.link(camera)
    camera.rotation_mode = 'QUATERNION'
    camera.data.sensor_fit = 'HORIZONTAL'
    camera.data.sensor_width = 36
    camera.data.lens = lens
    animation = camera.animation_data_create()
    action = bpy.data.actions.new(name)
    slot = action.slots.new(camera.id_type, name)
    bag = action.layers.new('跟拍').strips.new(type='KEYFRAME').channelbag(slot, ensure=True)
    animation.action = action
    animation.action_slot = slot
    linear = bpy.types.Keyframe.bl_rna.properties['interpolation'].enum_items['LINEAR'].value
    for path, values in [('location', location), ('rotation_quaternion', rotations)]:
        for axis, column in enumerate(values.T):
            curve = bag.fcurves.new(path, index=axis)
            keys = curve.keyframe_points
            keys.add(len(frames))
            keys.foreach_set('co', np.column_stack((frames, column)).astype('f').ravel())
            keys.foreach_set('interpolation', np.full(len(frames), linear, 'i'))
            curve.update()
    scene.timeline_markers.new(name, frame=frames[0]).camera = camera
    return camera


def main():
    scene = bpy.context.scene
    version = scene.get('dance_version')
    testing = version == 9 or '--test' in sys.argv
    if '--v17' in sys.argv:
        if version != 17:
            raise ValueError('第十七版需要对应全曲工程')
    elif '--v16' in sys.argv:
        if version != 16:
            raise ValueError('第十六版需要对应全曲工程')
    elif '--v15' in sys.argv:
        if version != 15:
            raise ValueError('第十五版需要对应全曲工程')
    elif '--v14' in sys.argv:
        if version != 14:
            raise ValueError('第十四版需要对应全曲工程')
    elif '--v13' in sys.argv:
        if version != 13 and not (testing and version == 12):
            raise ValueError('第十三版需要对应全曲工程，可用十二版 --test 试算')
        version = 13
    elif '--v12' in sys.argv:
        if version != 12 and not (testing and version == 11):
            raise ValueError('第十二版需要对应全曲工程，可用十一版 --test 试算')
        version = 12
    edition = {11: '第十一版', 12: '第十二版', 13: '第十三版', 14: '第十四版',
               15: '第十五版', 16: '第十六版', 17: '第十七版'}.get(version, '第十版')
    if version not in range(9,18) or scene.frame_start != 1 or scene.render.fps / scene.render.fps_base != 60:
        raise ValueError('需要第九至十七版 60fps 全曲工程')
    if not testing and Path(bpy.data.filepath).name != f'复梦天使_全曲_60fps_{edition}.blend':
        raise ValueError('请从对应全曲工程生成分镜')
    frames = list(range(1, scene.frame_end + 1))
    starts = [1 + round((1 / 15.6 + (row[0] - 1) * 4 / 2.6) * 60) for row in SCORE]
    starts[0] = 1
    starts.append(scene.frame_end + 1)
    if min(np.diff(starts)) <= 0:
        raise ValueError('全曲时长与镜头表不匹配')
    scene.frame_set(1)
    arms = sorted((obj for obj in scene.objects if obj.type == 'ARMATURE' and obj.name.endswith('皮肤_arm')),
                  key=lambda arm: arm.matrix_world.translation.x)
    if len(arms) != 3:
        raise ValueError('未找到三人骨架')
    points = np.stack([skeleton(arm, frames) for arm in arms], axis=1)
    for marker in list(scene.timeline_markers):
        if marker.camera:
            scene.timeline_markers.remove(marker)
    cuts = {}
    for row, start, stop in zip(SCORE, starts, starts[1:]):
        if version >= 13:
            row = group_shot(row)
        mode = row[1]
        subject = arms[mode].name.removesuffix('皮肤_arm') if isinstance(mode, int) else mode
        name = f'{row[0]:03d} · {subject} · {row[2]}'
        steady = version >= 12 and row[0] in STEADY_BARS
        if steady:
            row = (*row[:7], 65, *row[8:])
        location, rotations, height = compose(points[start-1:stop-1], row, version>=11, steady)
        camera = camera_track(scene, name, row[7], frames[start-1:stop-1], location, rotations)
        cuts[start] = camera.name
        if start == 1:
            scene.camera = camera
        print(f'{start:5d} {name} {height[0]:.2f} -> {height[-1]:.2f} m')
    scene.frame_set(1)
    if not testing:
        output = FOLDER / '动作' / edition / '镜头.json'
        output.parent.mkdir(parents=True, exist_ok=True)
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(FOLDER / f'复梦天使_分镜_60fps_{edition}.blend'), compress=True)
        output.write_text(json.dumps(cuts, ensure_ascii=False, indent=2), encoding='utf8')
    print('Shots', len(cuts), 'TEST ONLY' if testing else 'SAVED', flush=True)


if __name__ == '__main__':
    main()
