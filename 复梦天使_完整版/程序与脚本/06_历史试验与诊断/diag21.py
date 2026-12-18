import bpy, bmesh
from mathutils import Vector
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\星环舞台_lookdev.blend")
scene=bpy.context.scene
scene.cycles.samples=16
scene.render.resolution_x=900; scene.render.resolution_y=675
cam=bpy.data.cameras.new("face"); cam.lens=85; cam.clip_start=.01
co=bpy.data.objects.new("facecam",cam); scene.collection.objects.link(co)
co.location=(0,-2.4,1.18)
co.rotation_euler=(Vector((0,-.78,1.15))-co.location).to_track_quat('-Z','Y').to_euler()
scene.camera=co
o=[x for x in bpy.data.objects if x.name.endswith("_mesh")][0]
# inspect 发 base material links
for m in o.data.materials:
    if m and m.name.split(".")[0]=="发":
        print("MAT",m.name,[l.from_node.name+"."+l.from_socket.name+"->"+l.to_node.name+"."+l.to_socket.name for l in m.node_tree.links])
        tex=m.node_tree.nodes.get("mmd_base_tex")
        print("   tex vec linked",tex.inputs[0].is_linked, "img",tex.image.name, tex.image.alpha_mode)
        grp=m.node_tree.nodes.get("mmd_tex_uv")
        print("   group",grp.node_tree.name if grp else None)
# variant: no solidify
for mm in o.modifiers:
    if mm.type=='SOLIDIFY': mm.show_render=False
scene.render.filepath=r"E:\MMD\制作\diag_h_nosolid.png"
bpy.ops.render.render(write_still=True)
