import bpy, bmesh
from mathutils import Vector
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\星环舞台_lookdev.blend")
scene=bpy.context.scene
scene.cycles.samples=8
scene.render.resolution_x=640; scene.render.resolution_y=480
cam=bpy.data.cameras.new("face"); cam.lens=85; cam.clip_start=.01
co=bpy.data.objects.new("facecam",cam); scene.collection.objects.link(co)
co.location=(0,-2.4,1.18)
co.rotation_euler=(Vector((0,-.78,1.15))-co.location).to_track_quat('-Z','Y').to_euler()
scene.camera=co
o=[x for x in bpy.data.objects if x.name.endswith("_mesh")][0]
for mm in o.modifiers:
    if mm.type=='SOLIDIFY': mm.show_render=False
names=[m.name.split(".")[0] for m in o.data.materials]
fa=[i for i,n in enumerate(names) if n=="发+"]
hair=[i for i,n in enumerate(names) if n=="发"]
# 1: 发+ -> pure Transparent BSDF only
m=o.data.materials[fa[0]]
t=m.node_tree
out=[n for n in t.nodes if n.bl_idname=="ShaderNodeOutputMaterial"][0]
tr=[n for n in t.nodes if n.bl_idname=="ShaderNodeBsdfTransparent"][0]
print("TRANSPARENT color",tuple(tr.inputs[0].default_value))
t.links.new(tr.outputs[0],out.inputs[0])
scene.render.filepath=r"E:\MMD\制作\diag_pure_trans.png"; bpy.ops.render.render(write_still=True)
# 2: delete 发+ faces
bm=bmesh.new(); bm.from_mesh(o.data)
dele=[f for f in bm.faces if f.material_index in fa]
bmesh.ops.delete(bm,geom=dele,context='FACES')
bm.to_mesh(o.data); bm.free()
scene.render.filepath=r"E:\MMD\制作\diag_del_fa.png"; bpy.ops.render.render(write_still=True)
