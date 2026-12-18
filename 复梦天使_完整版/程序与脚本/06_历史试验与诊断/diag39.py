import bpy
from mathutils import Vector
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\星环舞台_lookdev.blend")
scene=bpy.context.scene
scene.cycles.samples=8
scene.render.resolution_x=640; scene.render.resolution_y=480
o=[x for x in bpy.data.objects if x.name.endswith("_mesh") and "艾尔妲" in x.name][0]
for i,m in enumerate(o.data.materials):
    if "发" in m.name:
        t=m.node_tree.nodes.get("mmd_base_tex")
        print("slot",i,repr(m.name),"matalpha",m.mmd_material.alpha,"img",t.image.name if t else None,"amode",t.image.alpha_mode if t else None)
# camera on her head
cam=bpy.data.cameras.new("f"); cam.lens=85; cam.clip_start=.01
co=bpy.data.objects.new("fc",cam); scene.collection.objects.link(co)
co.location=(1.0,-1.2,1.75)
co.rotation_euler=(Vector((1.10,.43,1.72))-co.location).to_track_quat('-Z','Y').to_euler()
scene.camera=co
scene.render.filepath=r"E:\MMD\制作\diag_aierda_head.png"; bpy.ops.render.render(write_still=True)
