import bpy, numpy as np
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\星环舞台_lookdev.blend")
o=[x for x in bpy.data.objects if x.name.endswith("_mesh")][0]
names=[m.name.split(".")[0] for m in o.data.materials]
hair=o.data.materials[names.index("发")]
t=hair.node_tree
grp=[n for n in t.nodes if n.bl_idname=="ShaderNodeGroup"]
for g in grp:
    print("GROUP",g.name,g.node_tree.name)
    for n in g.node_tree.nodes:
        if n.bl_idname=="ShaderNodeUVMap": print("   uvm",n.uv_map)
    for l in g.node_tree.links: print("   link",l.from_node.name,l.from_socket.name,"->",l.to_node.name,l.to_socket.name)
tex=t.nodes.get("mmd_base_tex")
print("发 tex vector linked",tex.inputs[0].is_linked,"->",tex.inputs[0].links[0].from_socket.name if tex.inputs[0].is_linked else None)
# render ONLY 发 by deleting 发+ faces, with solidify ON -> hair should show with outline
import bmesh
me=o.data
fa=[i for i,n in enumerate(names) if n=="发+"]
bm=bmesh.new(); bm.from_mesh(me)
bmesh.ops.delete(bm,geom=[f for f in bm.faces if f.material_index in fa],context='FACES')
bm.to_mesh(me); bm.free()
scene=bpy.context.scene
scene.cycles.samples=8
scene.render.resolution_x=640; scene.render.resolution_y=480
from mathutils import Vector
cam=bpy.data.cameras.new("face"); cam.lens=85; cam.clip_start=.01
co=bpy.data.objects.new("facecam",cam); scene.collection.objects.link(co)
co.location=(0,-2.4,1.18)
co.rotation_euler=(Vector((0,-.78,1.15))-co.location).to_track_quat('-Z','Y').to_euler()
scene.camera=co
scene.render.filepath=r"E:\MMD\制作\diag_hair_only.png"; bpy.ops.render.render(write_still=True)
