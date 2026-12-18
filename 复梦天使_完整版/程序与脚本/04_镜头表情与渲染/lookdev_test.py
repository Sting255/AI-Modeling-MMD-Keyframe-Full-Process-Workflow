"""Look-development test poses on top of the clean stage project.

Opens 星环舞台.blend, applies a few test expressions and arm poses, renders one
still per camera and saves a separate file.  The clean project is never
modified, so a VMD import later starts from untouched rigs and shape keys.

Usage:
    blender -b --python-exit-code 1 -P lookdev_test.py
"""
from pathlib import Path
from math import radians

import bpy

folder = Path(__file__).resolve().parents[1] / '制作'
bpy.ops.wm.open_mainfile(filepath=str(folder / '星环舞台.blend'))
scene = bpy.context.scene
cast = sorted([obj for obj in scene.objects if obj.name.endswith('_mesh')], key=lambda obj: obj.dimensions.z)
lead, right, left = cast

# The lead had her eyes closed in the first test render: まばたき is the blink
# key and must stay at zero for an open-eyed look.
lead.data.shape_keys.key_blocks['まばたき'].value = 0
lead.data.shape_keys.key_blocks['笑い'].value = .22
lead.data.shape_keys.key_blocks['にこり'].value = .5
lead_rig = lead.parent
lead_rig.data.bones.active = lead_rig.data.bones.get('腕.L')
for side, angle in (('L', -1.08), ('R', 1.08)):
    upper = lead_rig.pose.bones.get(f'腕.{side}')
    elbow = lead_rig.pose.bones.get(f'ひじ.{side}')
    if upper:
        upper.rotation_mode = 'XYZ'
        upper.rotation_euler[1] = angle
    if elbow:
        elbow.rotation_mode = 'XYZ'
        elbow.rotation_euler[1] = -angle * .14
head = lead_rig.pose.bones.get('頭')
if head:
    head.rotation_mode = 'XYZ'
    head.rotation_euler = (radians(5), radians(2), radians(-8))
for mesh, weight in zip(cast, (.52, .28, .2)):
    if mesh != lead:
        for key, scale in (('笑い', .42), ('にこり', 1.0)):
            block = mesh.data.shape_keys.key_blocks.get(key)
            if block:
                block.value = weight * scale

cameras = {obj.name: obj for obj in scene.objects if obj.type == 'CAMERA'}
wide = cameras['镜头 A · 星环全景']
portrait = cameras['镜头 B · 德蕾琪娜主镜']
bpy.ops.wm.save_as_mainfile(filepath=str(folder / '星环舞台_测试姿态.blend'))
for camera, name in ((wide, '分镜测试_A_三人全景.png'), (portrait, '分镜测试_B_德蕾琪娜主镜.png')):
    scene.camera = camera
    scene.render.filepath = str(folder / name)
    bpy.ops.render.render(write_still=True)
    print('rendered', name)
