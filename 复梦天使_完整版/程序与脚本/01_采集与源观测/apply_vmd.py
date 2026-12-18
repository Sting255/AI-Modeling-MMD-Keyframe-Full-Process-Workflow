"""Apply one exported VMD to one rig in the clean stage project.

Usage:
    blender -b --python-exit-code 1 -P apply_vmd.py -- <vmd> <rig_name> [frame_start]

`<rig_name>` is the armature object name, for example a name ending in `_arm`.
The clean project is opened and written back to a new file named after the
rig, so the stage itself stays reusable for the other two dancers.
"""
import sys
from pathlib import Path

import bpy

folder = Path(__file__).resolve().parents[1] / '制作'
argv = sys.argv[sys.argv.index('--') + 1:]
if len(argv) < 2:
    raise SystemExit('usage: apply_vmd.py -- <vmd> <rig_name> [frame_start]')
vmd_path = Path(argv[0]).resolve()
rig_name = argv[1]
frame_start = int(argv[2]) if len(argv) > 2 else 1

bpy.ops.wm.open_mainfile(filepath=str(folder / '星环舞台.blend'))
scene = bpy.context.scene
rig = scene.objects.get(rig_name)
if rig is None or rig.type != 'ARMATURE':
    raise SystemExit(f'armature not found: {rig_name}')
if not vmd_path.is_file():
    raise SystemExit(f'vmd not found: {vmd_path}')

for obj in scene.objects:
    obj.select_set(False)
rig.select_set(True)
bpy.context.view_layer.objects.active = rig
result = bpy.ops.mmd_tools.import_vmd(
    filepath=str(vmd_path),
    scale=0.08,
    margin=frame_start - 1,
    bone_mapper='PMX',
    use_pose_mode=False,
    create_new_action=True,
    use_nla=False,
    update_scene_settings=False,
)
if 'FINISHED' not in result:
    raise SystemExit(f'vmd import failed: {result}')

action = rig.animation_data.action if rig.animation_data else None
if action is None:
    raise SystemExit('no action was created on the rig')
keys = len(action.fcurves[0].keyframe_points) if len(action.fcurves) else 0
print(f'[vmd] rig={rig_name} action={action.name} fcurves={len(action.fcurves)} first_curve_keys={keys}')

output = folder / f'星环舞台_{rig_name.replace("_arm", "")}_动作.blend'
bpy.ops.wm.save_as_mainfile(filepath=str(output))
print('[vmd] saved', output)
