"""Report which standard VMD bone names each imported rig provides.

The FlowHMR VMD exporter writes MMD standard bone names.  This lists, per rig,
the bones those names map to after MMD Tools import, and flags missing ones.

Usage:
    blender -b --python-exit-code 1 -P check_vmd_bones.py
"""
from pathlib import Path

import bpy

folder = Path(__file__).resolve().parents[1] / '制作'
bpy.ops.wm.open_mainfile(filepath=str(folder / '场景.blend'))

CENTER = ['センター', '下半身', '上半身', '上半身2', '首', '頭']
SIDED = ['足', 'ひざ', '足首', 'つま先', '足先EX', '肩', '腕', 'ひじ', '手首']
for finger, digits in (('人指', '１２３'), ('中指', '１２３'), ('小指', '１２３'), ('薬指', '１２３'), ('親指', '０１２')):
    SIDED += [finger + digit for digit in digits]
BODY = CENTER + [side + name for side in ('左', '右') for name in SIDED]


def blender_name(vmd_name):
    """MMD Tools moves the 左/右 prefix to a .L/.R suffix on import."""
    if vmd_name.startswith('左'):
        return vmd_name[1:] + '.L'
    if vmd_name.startswith('右'):
        return vmd_name[1:] + '.R'
    return vmd_name

for rig in sorted((obj for obj in bpy.context.scene.objects if obj.type == 'ARMATURE'), key=lambda obj: obj.name):
    names = {bone.name for bone in rig.data.bones}
    missing = [name for name in BODY if blender_name(name) not in names]
    print(f"[bones] {rig.name}: total={len(names)} standard_found={len(BODY) - len(missing)}/{len(BODY)}")
    print(f"[bones]   missing={missing}")
    if rig.name.startswith('德蕾琪娜'):
        for probe in ('腕', 'ひじ', '手首', '足', 'ひざ', '足首', 'つま先', '肩', '人指', '親指'):
            hits = sorted(name for name in names if probe in name)[:8]
            print(f"[bones]   probe {probe}: {hits}")
