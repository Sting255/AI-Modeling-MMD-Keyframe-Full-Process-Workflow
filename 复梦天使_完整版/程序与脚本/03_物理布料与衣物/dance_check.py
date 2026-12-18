from pathlib import Path
import json
import struct
import subprocess
import sys
import tempfile

import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from dance import OUT, COUNT, apply, rigs


def export(arm, data):
    path = OUT / (arm.name.removesuffix('皮肤_arm') + '_复梦天使.vmd')
    keys = [key for key in data if key.startswith(arm.name + '/')]
    layout = np.dtype([('name', 'S15'), ('frame', '<u4'), ('position', '<3f4'),
                       ('rotation', '<4f4'), ('bezier', 'u1', 64)])
    records = np.zeros(COUNT, dtype=layout)
    assert records.itemsize == 111
    records['frame'] = np.arange(COUNT)
    linear = [20] * 8 + [107] * 8
    records['bezier'] = sum((linear[axis:] + [0] * axis for axis in range(4)), [])
    with path.open('wb') as stream:
        stream.write(struct.pack('<30s20sI', b'Vocaloid Motion Data 0002', arm.parent.name.encode('cp932', errors='replace'), COUNT * len(keys)))
        for key in keys:
            _, bone, kind = key.split('/')
            pose = arm.pose.bones['全ての親' if bone == 'root' else bone]
            records['name'] = pose.mmd_bone.name_j.encode('cp932')
            rest = np.array(pose.bone.matrix_local)[:3, :3][[0, 2, 1]]
            records['position'] = 0
            if kind == 'p':
                records['position'] = data[key][:, [0, 2, 1]] / .08
                records['rotation'] = [0, 0, 0, 1]
            else:
                records['rotation'][:, :3] = -data[key][:, 1:] @ rest.T
                records['rotation'][:, 3] = data[key][:, 0]
            stream.write(records.tobytes())
        stream.write(struct.pack('<IIIIII?I', 0, 0, 0, 0, 1, 0, True, 4))
        for side in ('.L', '.R'):
            for part in ('足ＩＫ', 'つま先ＩＫ'):
                name = arm.pose.bones[part + side].mmd_bone.name_j
                stream.write(struct.pack('<20s?', name.encode('cp932'), False))
    print('VMD', path.name, path.stat().st_size, flush=True)


def sample(scene, arms):
    frames = sorted(set(range(1, COUNT + 1, 60)) | {1, 165, 510, 750, 1026, 1290, 1405, 1624,
                    2055, 2091, 2270, 2385, 2450, 2918, 3479, 3493, 3496, 3499, 3503, 4018, 4420, 5650, COUNT})
    names = ['頭', '首', '下半身'] + [part + suffix for suffix in ('.L', '.R') for part in
                                     ('腕', 'ひじ', '手首', '中指１', '足', 'ひざ', '足首', 'つま先')]
    if any(flag in sys.argv for flag in ('--v14', '--v15', '--v16', '--v17')):
        events = json.loads((OUT/'横跳候选.json').read_text('utf8'))
        frames = sorted(set(frames) | {1+round(event[field]/2) for group in events.values()
                                      for event in group for field in ('start', 'peak', 'end')})
    if any(f'--v{number}' in sys.argv for number in range(2,16)):
        names += [part+suffix for suffix in ('.L','.R') for part in ('親指２','人指３','中指３','薬指３','小指３')]
    with np.load(OUT / 'dance_targets.npz') as archive:
        targets = {key: archive[key] for key in archive.files}
    checks = {arm.name: [] for arm in arms}
    soles = {arm.name: [] for arm in arms}
    points = []
    for frame in frames:
        scene.frame_set(frame)
        actors = []
        for arm in arms:
            matrix = arm.matrix_world
            actors.append([tuple(matrix @ arm.pose.bones[name].head) for name in names])
            for suffix in ('.L', '.R'):
                target = targets[arm.name + '/ankle' + suffix][frame-1]
                for part in ('足首', '足首D'):
                    actual = np.array(matrix @ arm.pose.bones[part + suffix].head)
                    checks[arm.name].append(float(np.linalg.norm(target - actual)))
            mesh = scene.objects[arm.name.removesuffix('_arm') + '_mesh']
            evaluated = mesh.evaluated_get(bpy.context.evaluated_depsgraph_get())
            vertices = np.empty(len(evaluated.data.vertices) * 3, dtype='f')
            evaluated.data.vertices.foreach_get('co', vertices)
            soles[arm.name].append(float(vertices[2::3].min() + evaluated.matrix_world.translation.z))
        points.append(actors)
    np.savez(OUT / 'dance_samples.npz', frames=frames, points=points, names=names)
    stats = {}
    for arm in arms:
        name = arm.name
        stats[name] = {'samples': len(frames), 'ankle_max_m': max(checks[name]),
                       'mesh_min_m': min(soles[name]), 'mesh_median_m': float(np.median(soles[name])),
                       'mesh_max_m': max(soles[name]), 'lowest_frame': frames[np.argmin(soles[name])]}
        print(name, stats[name], flush=True)
    (OUT / 'dance_check.json').write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding='utf8')


def preview(scene):
    scene.render.resolution_percentage = 40
    scene.cycles.samples = 3
    scene.render.use_persistent_data = True
    scene.camera = next(obj for obj in scene.objects if obj.name.startswith('镜头 B'))
    clips = [(128, 188), (710, 794), (2040, 2112), (3456, 3534), (5500, 5608)]
    video = OUT / 'dance_preview.mp4'
    command = ['ffmpeg', '-v', 'error', '-y', '-f', 'image2pipe', '-framerate', '15', '-i', '-',
               '-c:v', 'libx264', '-preset', 'fast', '-crf', '16', '-pix_fmt', 'yuv420p',
               '-movflags', '+faststart', str(video)]
    with tempfile.TemporaryDirectory(dir=OUT) as temp, subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        path = Path(temp) / 'frame.png'
        scene.render.filepath = str(path)
        for first, last in clips:
            print('Preview', first, last, flush=True)
            for frame in range(first, last, 2):
                scene.frame_set(frame)
                bpy.ops.render.render(write_still=True)
                encoder.stdin.write(path.read_bytes())
        encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError('ffmpeg preview failed')


def verify_vmd(scene):
    source = np.load(OUT / 'dance_samples.npz')
    report = {}
    for actor, arm in enumerate(rigs(scene)):
        scene.frame_set(1)
        path = OUT / (arm.name.removesuffix('皮肤_arm') + '_复梦天使.vmd')
        arm.parent.location = (0, 0, 0)
        arm.parent.rotation_euler.z = 0
        bpy.ops.object.select_all(action='DESELECT')
        arm.hide_set(False)
        arm.select_set(True)
        bpy.context.view_layer.objects.active = arm
        result = bpy.ops.mmd_tools.import_vmd(filepath=str(path), scale=.08, margin=0, bone_mapper='PMX',
                    use_pose_mode=False, create_new_action=True, use_nla=False, update_scene_settings=False)
        assert 'FINISHED' in result and tuple(arm.animation_data.action.frame_range) == (1, COUNT), arm.animation_data.action.frame_range
        errors = []
        for index, frame in enumerate(source['frames']):
            scene.frame_set(int(frame))
            points = [tuple(arm.matrix_world @ arm.pose.bones[str(name)].head) for name in source['names']]
            errors.append(np.linalg.norm(points - source['points'][index, actor], axis=1))
        report[arm.name] = float(np.max(errors))
        print('VMD check', arm.name, report[arm.name], flush=True)
    (OUT / 'dance_roundtrip.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    assert max(report.values()) < .001, report


def main():
    scene = bpy.context.scene
    if '--roundtrip' in sys.argv:
        verify_vmd(scene)
        return
    arms = apply(scene)
    if '--vmd' in sys.argv:
        with np.load(OUT / 'dance_motion.npz') as archive:
            for arm in arms:
                export(arm, archive)
    if '--sample' in sys.argv:
        sample(scene, arms)
    if '--stills' in sys.argv:
        scene.render.resolution_percentage = 46
        scene.cycles.samples = 4
        scene.camera = next(obj for obj in scene.objects if obj.name.startswith('镜头 B'))
        for frame in [1, 521, 1615, 2092, 3496, 4351, 5680]:
            scene.frame_set(frame)
            scene.render.filepath = str(OUT / f'dance_test_{frame:04d}.png')
            bpy.ops.render.render(write_still=True)
    if '--preview' in sys.argv:
        preview(scene)


if __name__ == '__main__':
    main()
