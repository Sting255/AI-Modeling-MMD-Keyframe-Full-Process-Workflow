import bpy, bmesh, numpy as np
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
me=o.data
names=[m.name.split(".")[0] for m in me.materials]
fa=[i for i,n in enumerate(names) if n=="发+"]
hair=[i for i,n in enumerate(names) if n=="发"]
def vertset(idx):
    s=set()
    for p in me.polygons:
        if p.material_index in idx: s.update(p.vertices)
    return s
vf=vertset(fa); vh=vertset(hair)
print("发+ verts",len(vf),"发 verts",len(vh),"shared",len(vf&vh))
# test: push 发+ verts outward along normal by 1mm
for mm in o.modifiers:
    if mm.type=='SOLIDIFY': mm.show_render=False
me.calc_loop_triangles()
nrm={}
for v in me.vertices: nrm[v.index]=v.normal.copy()
for vi in vf:
    me.vertices[vi].co += nrm[vi]*0.0012
me.update()
scene.render.filepath=r"E:\MMD\制作\diag_push.png"; bpy.ops.render.render(write_still=True)
