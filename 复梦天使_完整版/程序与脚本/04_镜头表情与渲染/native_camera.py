import json
from pathlib import Path
import sys

import numpy as np


def design(directory):
    from native_metrics import DATA, fk
    from scipy.interpolate import PchipInterpolator
    from scipy.ndimage import gaussian_filter1d, maximum_filter1d

    data = np.load(directory/'motion.npz')
    rigs = json.loads((DATA/'dance_rig.json').read_text('utf8'))
    samples = []
    roots = []
    for index, (name, rig) in enumerate(rigs.items()):
        rotations = {key.split('/')[1]: data[key] for key in data.files
                     if key.startswith(name+'/') and key.endswith('/q')}
        points = fk(rig, data[name+'/root/p'], data['scale'][index], rotations)
        roots.append(points['下半身'])
        samples.append(points['頭']+[0, 0, .32])
        for side in ('.L', '.R'):
            samples.extend([points['中指１'+side]+[0, 0, .1], points['ひじ'+side],
                            points['足首'+side]-[0, .1, .14]])
    frames = data['frame']
    cues = np.array([
        (0, 0, 1.38, 7.35), (248, -7, .79, 5.1), (635, 10, .54, 5.6),
        (975, 2, 1.32, 6.3), (1370, -13, 1.04, 5.2), (1720, 0, .78, 5.9),
        (1830, 0, .68, 6.15), (1935, 0, .68, 6.15), (2150, 5, 1.08, 5.4),
        (2550, 14, .63, 5.1), (2860, 0, 1.28, 6.45), (3090, -10, .87, 5.1),
        (3440, 0, .52, 5.9), (3860, 13, 1.37, 5.35), (4190, 0, .64, 6.1),
        (4620, 0, .95, 5.3), (4930, -9, 1.48, 6.35), (5340, 11, .72, 5.25),
        (5660, 0, .93, 5.6), (5900, -5, .56, 6.2), (6320, 9, 1.24, 5.4),
        (6700, 0, .8, 5.9), (6980, -25, 1.45, 5.05), (7290, 0, .71, 5.7),
        (7620, 12, .96, 5.3), (8060, -8, 1.39, 6.0), (8470, 0, .55, 6.1),
        (8790, 13, .88, 5.25), (9210, 0, 1.32, 6.25), (9620, -14, .72, 5.2),
        (10040, 0, 1.18, 6.3), (10480, 10, .55, 5.45), (10860, 0, .84, 6.05),
        (11120, -5, 1.04, 5.25), (11360, 0, .89, 6.45), (11445, 0, .89, 6.45)])
    yaw, height, distance = PchipInterpolator(cues[:, 0], cues[:, 1:])(frames).T
    yaw = np.deg2rad(yaw)
    center = gaussian_filter1d(np.mean(roots, axis=0), 48, axis=0)
    center[:, 2] = .96
    center[1820:1941] = center[1880].copy()
    center = gaussian_filter1d(center, 28, axis=0)
    right = np.stack([np.cos(yaw), np.sin(yaw), np.zeros_like(yaw)], 1)
    spread = ((np.stack(roots, 1)-center[:, None])*right[:, None]).sum(2)
    offset = gaussian_filter1d(.5*(spread.min(1)+spread.max(1)), 35)
    center += right*offset[:, None]
    forward = np.stack([-np.sin(yaw), np.cos(yaw), (.96-height)/distance], 1)
    forward /= np.linalg.norm(forward, axis=1)[:, None]
    up = np.cross(right, forward)
    relative = np.stack(samples, 1)-center[:, None]
    def project(axis):
        return np.einsum('ijk,ik->ij', relative, axis)
    required = (np.maximum((abs(project(right))+.14)/.445,
                           abs(project(up))/(.448*9/16))*40/36-project(forward)).max(1)
    distance = gaussian_filter1d(np.maximum(distance, maximum_filter1d(required, 151)), 32)
    distance = np.maximum(required, distance)
    eye = center-distance[:, None]*forward
    np.savez(directory/'camera.npz', eye=eye, center=center)
    np.savetxt(directory/'镜头表.csv', cues, delimiter=',', fmt=['%d','%.1f','%.2f','%.2f'],
               header='source_frame,yaw_deg,guide_height_m,guide_distance_m', comments='')
    print(distance.min(), distance.max(), np.linalg.norm(np.diff(eye, axis=0), axis=1).max())


def bake():
    import bpy
    from mathutils import Vector

    directory = Path(bpy.data.filepath).parent
    data = np.load(directory/'camera.npz')
    scene = bpy.context.scene
    camera = bpy.data.objects.new('三人主镜头', bpy.data.cameras.new('三人主镜头'))
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera.data.lens = 40
    camera.data.sensor_fit = 'HORIZONTAL'
    assert len(data['eye']) == scene.frame_end
    for index in sorted(set(range(0, scene.frame_end, 6)) | {scene.frame_end-1}):
        camera.location = data['eye'][index]
        camera.rotation_euler = (Vector(data['center'][index])-camera.location).to_track_quat('-Z', 'Y').to_euler()
        for channel in ('location', 'rotation_euler'):
            camera.keyframe_insert(data_path=channel, frame=index+1)
    scene.frame_set(1)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(directory/'运镜.blend'), copy=True)


if __name__ == '__main__':
    if 'bpy' in sys.modules:
        bake()
    else:
        design(Path(sys.argv[1]))
