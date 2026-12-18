from pathlib import Path
import sys

import bpy
import numpy as np


tools = Path(__file__).resolve().parent
sys.path.insert(0,str(tools))
from dance_physics import _channels
from cuff_check import meshes, Cuff, windows, folder
from verify_v3 import interpolate


scene = bpy.context.scene
with np.load(folder/'dance_motion.npz') as data:
    for obj in meshes:
        arm = obj.find_armature()
        channels = _channels(arm)
        for suffix in ('.L','.R'):
            bone = arm.pose.bones['腕'+suffix]
            values = interpolate(data[arm.name+'/'+bone.name+'/q'],True)[:-1]
            for axis,curve in channels[bone.path_from_id('rotation_quaternion')].items():
                points = curve.keyframe_points
                coords = np.empty((len(points),2),'f')
                points.foreach_get('co',coords.ravel())
                coords[:,1] = values[:,axis]
                points.foreach_set('co',coords.ravel())
                curve.update()
        arm.animation_data.action.update_tag()
        arm.update_tag()
cuffs = [Cuff(index) for index in range(3)]
for index,start,stop in windows:
    if '--last' in sys.argv and index!=2:
        continue
    results = np.array([cuffs[index].count(frame) for frame in range(start-7,stop+8)])
    print(index,start,results.max(0),'cross',results[:,2:].sum(),np.where(results[:,2:].sum(1)>0)[0]+start-7,flush=True)
