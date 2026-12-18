"""Check that the clean stage project carries no test poses or expressions.

Usage:
    blender -b --python-exit-code 1 -P verify_clean_stage.py
"""
from pathlib import Path

import bpy

folder = Path(__file__).resolve().parents[1] / '制作'
bpy.ops.wm.open_mainfile(filepath=str(folder / '星环舞台.blend'))
scene = bpy.context.scene

problems = []


def is_identity_quaternion(value):
    return abs(value[0] - 1) < 1e-6 and all(abs(v) < 1e-6 for v in value[1:])


for obj in scene.objects:
    if obj.type == 'ARMATURE':
        if obj.animation_data and obj.animation_data.action:
            problems.append(f'{obj.name}: has action {obj.animation_data.action.name}')
        moved = [bone.name for bone in obj.pose.bones
                 if bone.rotation_mode != 'QUATERNION' and any(abs(v) > 1e-6 for v in bone.rotation_euler)]
        if moved:
            problems.append(f'{obj.name}: posed bones {moved}')
        twisted = [bone.name for bone in obj.pose.bones
                   if not is_identity_quaternion(bone.rotation_quaternion)]
        if twisted:
            problems.append(f'{obj.name}: rotated bones {twisted}')
        shifted = [bone.name for bone in obj.pose.bones if any(abs(v) > 1e-6 for v in bone.location)]
        if shifted:
            problems.append(f'{obj.name}: moved bones {shifted}')
    if obj.type == 'MESH' and obj.data.shape_keys:
        for block in obj.data.shape_keys.key_blocks:
            if block.name != 'Basis' and abs(block.value) > 1e-6:
                problems.append(f'{obj.name}: shape key {block.name} = {block.value}')

cameras = sorted(obj.name for obj in scene.objects if obj.type == 'CAMERA')
rigs = sorted(obj.name for obj in scene.objects if obj.type == 'ARMATURE')
print('[clean] rigs', rigs)
print('[clean] cameras', cameras)
print('[clean] frame range', scene.frame_start, scene.frame_end, 'fps', scene.render.fps)
print('[clean] problems', problems if problems else 'none')
if problems:
    raise SystemExit('clean stage still carries test data')
