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
names=[m.name.split(".")[0] for m in o.data.materials]
fa=[m for m in o.data.materials if m.name.split(".")[0]=="发+"]
hair=[m for m in o.data.materials if m.name.split(".")[0]=="发"]
print("hair obj slots",[ (i,repr(m.name)) for i,m in enumerate(o.data.materials) if m.name.split(".")[0] in ("发","发+")])
# which 发+ material slot actually has the 7572 faces?
import collections
cnt=collections.Counter(p.material_index for p in o.data.polygons)
for i,m in enumerate(o.data.materials):
    if m.name.split(".")[0]=="发+": print("slot",i,repr(m.name),"faces",cnt.get(i,0),"id",m.as_pointer())
# test: 发 material alpha forced 1.0 (opaque)
h=hair[0]
t=h.node_tree
mixn=[n for n in t.nodes if n.bl_idname=="ShaderNodeMixShader"][0]
for l in list(t.links):
    if l.to_node==mixn and l.to_socket==mixn.inputs[0]: t.links.remove(l)
mixn.inputs[0].default_value=1.0
scene.render.filepath=r"E:\MMD\制作\diag_hair_opaque.png"; bpy.ops.render.render(write_still=True)
