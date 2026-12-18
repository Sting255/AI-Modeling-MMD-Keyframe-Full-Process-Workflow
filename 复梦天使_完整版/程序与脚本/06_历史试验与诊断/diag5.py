import bpy
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\星环舞台_lookdev.blend")
scene=bpy.context.scene
scene.render.resolution_percentage=35
meshes=[o for o in scene.objects if o.name.endswith("_mesh")]
lead=meshes[0]
print("OBJ",lead.name,"slots",len(lead.data.materials))
print("poly mat idx range",min(p.material_index for p in lead.data.polygons),max(p.material_index for p in lead.data.polygons))
m=lead.modifiers["外轮廓 · 墨线"]
print("offset",m.offset,"flip",m.use_flip_normals,"rim",m.use_rim,"mat_off",m.material_offset,"thick",m.thickness,"vg",m.vertex_group)
print("solidify_mode",m.solidify_mode,"use_quality",m.use_quality_normals,"thickness_clamp",m.thickness_clamp)
# test: set thickness large-ish and material_offset correct
m.thickness=0.02
scene.render.filepath=r"E:\MMD\制作\diag_thick.png"
bpy.ops.render.render(write_still=True)
