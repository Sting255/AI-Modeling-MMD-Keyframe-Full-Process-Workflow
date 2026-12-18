import bpy
bpy.ops.wm.open_mainfile(filepath=r'E:\MMD\制作\场景.blend')
for o in bpy.context.scene.objects:
 if o.type=='ARMATURE' or o.name in ('德蕾琪娜皮肤','艾尔妲皮肤','林德薇恩皮肤') or (o.type=='MESH' and o.name.endswith('_mesh')):
  print('OBJ',repr(o.name),'TYPE',o.type,'PARENT',repr(o.parent.name if o.parent else None),'LOC',tuple(round(float(v),3) for v in o.location),'DIM',tuple(round(float(v),3) for v in o.dimensions))
print('MESH COUNT',sum(o.type=='MESH' for o in bpy.context.scene.objects),'OBJECT COUNT',len(bpy.context.scene.objects))
