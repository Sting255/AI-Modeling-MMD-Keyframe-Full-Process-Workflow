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
# A: solidify off
for mm in o.modifiers:
    if mm.type=='SOLIDIFY': mm.show_render=False
scene.render.filepath=r"E:\MMD\制作\diag_A.png"; bpy.ops.render.render(write_still=True)
# B: solidify on, 发+ slots made fully transparent
names=[m.name.split(".")[0] for m in o.data.materials]
fa=[i for i,n in enumerate(names) if n=="发+"]
fa_mats={o.data.materials[i] for i in fa}
for m in fa_mats:
    t=m.node_tree
    mixn=[n for n in t.nodes if n.bl_idname=="ShaderNodeMixShader"][0]
    for l in list(t.links):
        if l.to_node==mixn and l.to_socket==mixn.inputs[0]: t.links.remove(l)
    mixn.inputs[0].default_value=0.0
for mm in o.modifiers:
    if mm.type=='SOLIDIFY': mm.show_render=True
scene.render.filepath=r"E:\MMD\制作\diag_B.png"; bpy.ops.render.render(write_still=True)
