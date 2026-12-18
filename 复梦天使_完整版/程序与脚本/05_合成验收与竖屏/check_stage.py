import json
from pathlib import Path
import sys

import bpy
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import dance
from dance_physics import _Motion


scene = bpy.context.scene
frames = np.arange(1,scene.frame_end+1)
camera = scene.camera
matrix = np.asarray(camera.calc_matrix_camera(bpy.context.evaluated_depsgraph_get(),x=1920,y=1080) @ camera.matrix_world.inverted())
hands = []
report = {}
for arm in dance.rigs(scene):
    motion = _Motion(arm,frames)
    scale = arm.parent.parent.scale.x if scene.get('dance_version',0)>=6 else 1.
    hands.append([motion.point('中指１'+side)*scale for side in ('.L','.R')])
    points = [motion.point('頭',(0,0,.24))]
    for side in ('.L','.R'):
        points.extend(motion.point(name+side) for name in ('ひじ','手首','人指３','中指３','足首','つま先','ひざ'))
    coords = np.stack(points,axis=1)*scale@matrix[:,:3].T+matrix[:,3]
    screen = coords[:,:,:2]/coords[:,:,3:4]
    edges = {}
    for axis,sign,label in [(0,-1,'left'),(0,1,'right'),(1,1,'top'),(1,-1,'bottom')]:
        margin = (1-sign*screen[:,:,axis]).min(1)*.5
        edges[label] = [round(100*float(margin.min()),2),int(margin.argmin()+1)]
    report[arm.name] = edges
for start,stop in ([(2070,2196),(11011,11446)] if scene.get('dance_version',0)>=6 else [(2078,2193),(11019,11446)]):
    for index in range(2):
        distance = np.linalg.norm(hands[index][0]-hands[index+1][1],axis=1)[start-1:stop]*1000
        report[f'hand_{index}_{start}'] = [round(float(distance.mean()),2),round(float(distance.max()),2),int(distance.argmax()+start)]
        if scene.get('dance_version',0)>=6:
            delta = (hands[index+1][1]-hands[index][0])[start-1:stop]*1000
            target = [-26,30,0] if scene.get('dance_version',0)>=7 else [-6,26,0]
            error = np.linalg.norm(delta-target,axis=1)
            report[f'grip_error_{index}_{start}'] = [round(float(error.mean()),2),round(float(error.max()),2),int(error.argmax()+start)]
print(report,flush=True)
(dance.OUT/'构图与牵手.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
