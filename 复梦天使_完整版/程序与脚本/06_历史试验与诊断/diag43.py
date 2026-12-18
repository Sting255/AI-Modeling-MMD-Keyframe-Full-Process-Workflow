import bpy
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\复梦天使_舞台.blend")
s=bpy.context.scene
print("FPS",s.render.fps,"frames",s.frame_start,s.frame_end)
for c in bpy.data.collections: print("COLL",c.name,len(c.objects))
for o in bpy.data.objects:
    if o.type=='CAMERA': print("CAM",o.name,[round(v,2) for v in o.location])
for m in bpy.data.materials:
    if m.name in ("舞台紫","舞台洋红","舞台玫粉","荧光白","薄荷青","暖金","荧光棒 · 白","荧光棒 · 粉","荧光棒 · 青"):
        e=[n for n in m.node_tree.nodes if n.bl_idname=="ShaderNodeEmission"][0]
        print("MAT",m.name,[round(v,2) for v in e.inputs[0].default_value])
