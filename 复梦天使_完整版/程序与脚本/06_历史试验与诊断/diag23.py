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
for m in o.data.materials:
    if m.name.split(".")[0]=="发+":
        print("FA LINKS",[l.from_node.name+"."+l.from_socket.name+"->"+l.to_node.name+"."+l.to_socket.name for l in m.node_tree.links])
        t=m.node_tree.nodes.get("mmd_base_tex")
        print("FA tex vec linked",t.inputs[0].is_linked)
for mm in o.modifiers:
    if mm.type=='SOLIDIFY': mm.show_render=False
names=[m.name.split(".")[0] for m in o.data.materials]
fa=[i for i,n in enumerate(names) if n=="发+"]
hair=[i for i,n in enumerate(names) if n=="发"]
print("HAIRIDX",hair,"FAIDX",fa)
# check the hair material's own alpha output value
m=o.data.materials[hair[0]]
math=[n for n in m.node_tree.nodes if n.bl_idname=="ShaderNodeMath"]
print("HAIR math ops",[(n.operation,n.inputs[1].default_value) for n in math])
# test2: delete 发+ faces
bm=bmesh.new(); bm.from_mesh(o.data)
dele=[f for f in bm.faces if f.material_index in fa]
bmesh.ops.delete(bm,geom=dele,context='FACES')
bm.to_mesh(o.data); bm.free()
scene.render.filepath=r"E:\MMD\制作\diag_t2.png"
bpy.ops.render.render(write_still=True)
