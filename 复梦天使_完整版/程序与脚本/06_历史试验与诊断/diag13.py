import bpy
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\场景.blend")
meshes=[o for o in bpy.data.objects if o.name.endswith("_mesh")]
for o in meshes:
    for m in o.data.materials:
        if m and m.name.split(".")[0]=="发+":
            t=m.node_tree.nodes.get("mmd_base_tex")
            img=t.image if t else None
            print("OBJ",o.name,"MAT",m.name,"img",img.name if img else None,"depth",img.depth if img else None,"amode",img.alpha_mode if img else None)
            print("   uv",[u.name for u in o.data.uv_layers])
            print("   mmd flags", m.mmd_material.is_double_sided, m.mmd_material.enabled_toon_edge, m.mmd_material.alpha)
            print("   nodes",[n.bl_idname for n in m.node_tree.nodes])
