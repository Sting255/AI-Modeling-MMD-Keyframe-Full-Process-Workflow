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
print("OBJ modifiers",[(m.name,m.type,m.show_render) for m in o.modifiers])
print("hide_render",o.hide_render,"visible_camera",o.visible_camera,"display",o.display_type)
names=[m.name.split(".")[0] for m in o.data.materials]
# slot 10 and 11 are the SAME material -> check 发+ alpha nodes actually built
fa=o.data.materials[names.index("发+")]
print("FA nodes",[n.bl_idname for n in fa.node_tree.nodes])
mixn=[n for n in fa.node_tree.nodes if n.bl_idname=="ShaderNodeMixShader"][0]
print("FA mix factor linked",mixn.inputs[0].is_linked, mixn.inputs[0].links[0].from_node.name if mixn.inputs[0].is_linked else None)
for n in fa.node_tree.nodes:
    if n.bl_idname=="ShaderNodeMath":
        print("  ",n.name,n.operation,[(i.is_linked,i.default_value) for i in n.inputs])
# 发+ material may be assigned to SLOT 10 but its faces might use a different UV name
uvl=o.data.uv_layers["UVMap"]
print("uv active",o.data.uv_layers.active.name,o.data.uv_layers.active_render.name)
# what about vertex color / attribute named? check if material uses attribute
