"""blender -b 制作/动作联调.blend --python-exit-code 1 -P 制作工具/shots_test.py"""
from pathlib import Path
import sys
import json

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import shots

scene = bpy.context.scene
folder = shots.ROOT / '制作' / '分镜测试'
folder.mkdir(exist_ok=True)
arms = [scene.objects[name+'皮肤_arm'] for name in shots.CAST]
assert all(arm.animation_data for arm in arms)
cache = folder / '动作取样.npz'
sample = shots.sample


def sampled(scene, arms):
    if '--cached' in sys.argv:
        with np.load(cache) as data:
            return data['frames'], data['points']
    frames, points = sample(scene, arms)
    np.savez(cache,frames=frames,points=points)
    return frames,points


shots.sample = sampled
markers = shots.apply(scene)
assert len(markers) == len([marker for marker in scene.timeline_markers if marker.camera]) == 33
assert len(set(marker.camera.name for marker in markers)) == 7
report = []
for bar, code, start, stop in shots.schedule():
    margins = []
    for frame in [start,(start+stop)//2,stop]:
        scene.frame_set(frame)
        camera = scene.camera
        assert camera.name.startswith('镜头 '+code), (frame,camera.name,code)
        assert camera.data.dof.focus_object and camera.data.dof.focus_subtarget == '頭'
        for index,arm in enumerate(arms):
            if code=='C' and bar!=75 and index:
                continue
            head = arm.matrix_world @ arm.pose.bones['頭'].head
            head.z += [.22,.36,.31][index]
            points = [head]
            if code!='C' or bar==75:
                for side in ('.L','.R'):
                    foot = arm.matrix_world @ arm.pose.bones['足首'+side].head
                    foot.z = 0
                    points.append(foot)
            for point in points:
                view = world_to_camera_view(scene,camera,point)
                margins.append(min(view.x,view.y,1-view.x,1-view.y))
    report.append(dict(bar=bar,code=code,start=start,stop=stop,margin=round(min(margins),3)))
print('Camera checks:',report,flush=True)
(folder/'机位检查.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
scene.render.use_sequencer = False
scene.cycles.samples = 5
scene.render.resolution_percentage = 50
for frame in (3496,3485,3505,3511,1,291,521,640,750,1026,1760,4351,5680):
    scene.frame_set(frame)
    scene.render.filepath = str(folder/f'联调_{frame:04}_{scene.camera.name[3]}.png')
    bpy.ops.render.render(write_still=True)
