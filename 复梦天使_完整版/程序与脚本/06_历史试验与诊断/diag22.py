import bpy, collections
from mathutils import Vector
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\星环舞台_lookdev.blend")
scene=bpy.context.scene
scene.cycles.samples=8
scene.render.resolution_x=800; scene.render.resolution_y=600
cam=bpy.data.cameras.new("face"); cam.lens=85; cam.clip_start=.01
co=bpy.data.objects.new("facecam",cam); scene.collection.objects.link(co)
co.location=(0,-2.4,1.18)
co.rotation_euler=(Vector((0,-.78,1.15))-co.location).to_track_quat('-Z','Y').to_euler()
scene.camera=co
o=[x for x in bpy.data.objects if x.name.endswith("_mesh")][0]
dg=bpy.context.evaluated_depsgraph_get()
ev=o.evaluated_get(dg); em=ev.data
print("EVAL polys",len(em.polygons),"mats",len(em.materials))
cnt=collections.Counter(p.material_index for p in o.data.polygons)
names=[m.name.split(".")[0] for m in o.data.materials]
for k in sorted(cnt):
    if names[k] in ("发","发+","颜"): print(" slot",k,names[k],cnt[k])
# make 发 bright red emission
for i,m in enumerate(o.data.materials):
    if m.name.split(".")[0]=="发":
        t=m.node_tree
        for n in list(t.nodes): t.nodes.remove(n)
        e=t.nodes.new("ShaderNodeEmission"); e.inputs[0].default_value=(1,0,0,1)
        out=t.nodes.new("ShaderNodeOutputMaterial"); t.links.new(e.outputs[0],out.inputs[0])
for mm in o.modifiers:
    if mm.type=='SOLIDIFY': mm.show_render=False
scene.render.filepath=r"E:\MMD\制作\diag_h_red.png"
bpy.ops.render.render(write_still=True)
