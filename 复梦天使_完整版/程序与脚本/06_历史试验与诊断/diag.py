import bpy
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\星环舞台_lookdev.blend")
scene=bpy.context.scene
meshes=[o for o in scene.objects if o.name.endswith("_mesh")]
print("MESHES",[o.name for o in meshes])
for o in meshes[:3]:
    print(o.name, "mods", [(m.name,m.type) for m in o.modifiers])
    vg=[g.name for g in o.vertex_groups]
    print("  vg has edge:", "mmd_edge_scale" in vg, "count", len(vg))
    for mat in o.data.materials:
        if not mat: 
            print("  None slot"); continue
        names=[n.name for n in mat.node_tree.nodes] if mat.node_tree else []
        print("  mat",mat.name,"tex" , "mmd_base_tex" in names, "nodes",len(names), names[:6])
    break
