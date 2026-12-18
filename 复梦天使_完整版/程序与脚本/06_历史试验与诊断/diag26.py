import bpy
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
hair=[m for m in o.data.materials if m.name.split(".")[0]=="发"][0]
t=hair.node_tree
mixn=[n for n in t.nodes if n.bl_idname=="ShaderNodeMixShader"][0]
print("HAIR mix inputs",[(i.name,i.is_linked, getattr(i,'default_value',None)) for i in mixn.inputs])
print("HAIR alpha node",[ (n.name,n.bl_idname,[(i.name,i.is_linked,getattr(i,'default_value',None)) for i in n.inputs]) for n in t.nodes if n.bl_idname=="ShaderNodeMath"])
out=[n for n in t.nodes if n.bl_idname=="ShaderNodeOutputMaterial"][0]
print("OUT linked",out.inputs[0].is_linked, [l.from_node.name for l in out.inputs[0].links])
# force opaque red emission for 发
for l in list(t.links):
    if l.to_node==mixn: t.links.remove(l)
em=[n for n in t.nodes if n.bl_idname=="ShaderNodeEmission"][0]
for l in list(t.links):
    if l.to_node==em and l.to_socket==em.inputs[0]: t.links.remove(l)
em.inputs[0].default_value=(1,0,0,1)
t.links.new(em.outputs[0],out.inputs[0])
scene.render.filepath=r"E:\MMD\制作\diag_hair_red.png"; bpy.ops.render.render(write_still=True)
