import argparse
import json
from pathlib import Path
import sys

import bpy
import numpy as np

tools = Path(__file__).resolve().parent
sys.path.insert(0, str(tools))
import dance

production = tools.parent / '制作'


def read_array(data, key, shape):
    values = data[key]
    if values.shape != shape or not np.isfinite(values).all():
        raise ValueError(f'{key} expected {shape}, got {values.shape} or non-finite values')
    return values


def animate(scene, arm, scale, data):
    root = arm.parent
    root.rotation_euler.z = 0
    group = bpy.data.objects.new('舞者比例 · ' + arm.name, None)
    scene.collection.objects.link(group)
    group.scale = (scale,) * 3
    root.parent = group
    positions = read_array(data, arm.name + '/root/p', (dance.COUNT, 3))
    tracks = []
    for key in data.files:
        if not key.startswith(arm.name + '/') or key == arm.name + '/root/p':
            continue
        _, name, kind = key.split('/')
        if kind != 'q':
            raise ValueError(key)
        pose = arm.pose.bones[name]
        pose.rotation_mode = 'QUATERNION'
        values = read_array(data, key, (dance.COUNT, 4))
        tracks.append((name, pose.path_from_id('rotation_quaternion'), values))
    if not tracks:
        raise ValueError(f'No bone rotations for {arm.name}')
    for pose in arm.pose.bones:
        for constraint in pose.constraints:
            if constraint.type in {'IK', 'LIMIT_ROTATION'}:
                constraint.mute = True
    for owner, channels in ((root, [('走位', 'location', positions)]), (arm, tracks)):
        dance.curves(bpy.data.actions.new('原生60帧 · ' + owner.name), owner, channels)
    print(arm.name, len(tracks), 'bones, scale', scale, flush=True)


def assemble(directory):
    names = list(json.loads((production / '动作/dance_rig.json').read_text(encoding='utf8')))
    bpy.ops.wm.open_mainfile(filepath=str(production / '复梦天使_舞台.blend'))
    scene = bpy.context.scene
    if scene.rigidbody_world:
        scene.rigidbody_world.enabled = False
    scene.timeline_markers.clear()
    scene['native_60'] = True
    render = scene.render
    render.fps, render.fps_base = 60, 1
    render.frame_map_old = render.frame_map_new = 100
    render.resolution_x, render.resolution_y, render.resolution_percentage = 1920, 1080, 100
    render.pixel_aspect_x = render.pixel_aspect_y = 1
    with np.load(directory / 'motion.npz') as data:
        frames = data['frame']
        if frames.ndim != 1 or not frames.size or frames.dtype.kind not in 'iu' or np.any(frames < 0):
            raise ValueError('Expected non-negative source frame indices')
        dance.COUNT = len(frames)
        scene.frame_start, scene.frame_end = 1, dance.COUNT
        scene['source_frames'] = frames.tolist()
        scales = read_array(data, 'scale', (3,))
        focal = read_array(data, 'focal', ()).item()
        if focal <= 0 or np.any(scales <= 0):
            raise ValueError('Expected positive focal length and scales')
        camera = bpy.data.objects.new('固定机位', bpy.data.cameras.new('固定机位'))
        scene.collection.objects.link(camera)
        scene.camera = camera
        camera.location = read_array(data, 'camera', (3,))
        camera.rotation_euler = (np.pi / 2 + read_array(data, 'tilt', ()).item(), 0, 0)
        camera.data.sensor_fit = 'HORIZONTAL'
        camera.data.lens = focal * camera.data.sensor_width / 1920
        for name, scale in zip(names, scales, strict=True):
            animate(scene, scene.objects[name], scale, data)
    scene.frame_set(1)
    for name, scale in zip(names, scales):
        arm = scene.objects[name]
        mesh = scene.objects[name.removesuffix('_arm') + '_mesh']
        for obj in (arm, mesh):
            if not np.allclose(obj.matrix_world.to_scale(), scale):
                raise ValueError(f'Unexpected world scale for {obj.name}')
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(directory / 'stage.blend'), relative_remap=True, compress=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--full', action='store_true')
    parser.add_argument('--work-dir', type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
    assemble(args.work_dir or production / '原生60帧' / ('全曲' if args.full else '试拍'))
