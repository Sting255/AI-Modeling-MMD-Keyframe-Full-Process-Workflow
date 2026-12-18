import bpy, os, json, math
from mathutils import Vector
bpy.ops.preferences.addon_enable(module='bl_ext.user_default.mmd_tools')
bpy.ops.preferences.addon_enable(module='bl_ext.user_default.chery_stage')
bpy.ops.wm.save_userpref()
root=r'E:\MMD\制作\模型'
files=[os.path.join(root,'德蕾琪娜皮肤','德蕾琪娜皮肤.pmx'), os.path.join(root,'艾尔妲皮肤','艾尔妲皮肤.pmx'), os.path.join(root,'林德薇恩皮肤','林德薇恩皮肤.pmx')]
for filepath in files:
 print('IMPORTING',filepath,flush=True)
 result=bpy.ops.mmd_tools.import_model(filepath=filepath,types={'MESH','ARMATURE','PHYSICS','MORPHS'},scale=0.08,clean_model=True,remove_doubles=False)
 print('RESULT',result,flush=True)
print('OBJECTS',[(o.name,o.type) for o in bpy.context.scene.objects],flush=True)
mesh_objects=[o for o in bpy.context.scene.objects if o.type=='MESH']
for obj in mesh_objects:
 points=[obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
 print('MESH',obj.name,'dims',[round(x,3) for x in obj.dimensions], 'center', [round(x,3) for x in obj.location], flush=True)
bpy.ops.wm.save_as_mainfile(filepath=r'E:\MMD\制作\场景.blend')
