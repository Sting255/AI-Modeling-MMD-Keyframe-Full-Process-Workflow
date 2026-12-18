import bpy
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\星环舞台_lookdev.blend")
scene=bpy.context.scene
scene.render.resolution_percentage=50
meshes=[o for o in scene.objects if o.name.endswith("_mesh")]
scene.camera=bpy.data.objects["镜头 B · 德蕾琪娜主镜"]
for o in meshes:
    for m in o.data.materials:
        if m and m.name.split(".")[0]=="目影":
            print("EYESHADOW",o.name,m.name,"alpha",m.mmd_material.alpha,"diffuse",tuple(m.mmd_material.diffuse_color), "blend", m.blend_method if hasattr(m,'blend_method') else None)
# check alpha values of detail mats
lead=meshes[0]
for m in lead.data.materials:
    if m and m.mmd_material.alpha!=1:
        print("SEMI",m.name,m.mmd_material.alpha)
scene.cycles.samples=48
scene.render.filepath=r"E:\MMD\制作\diag_s48.png"
bpy.ops.render.render(write_still=True)
