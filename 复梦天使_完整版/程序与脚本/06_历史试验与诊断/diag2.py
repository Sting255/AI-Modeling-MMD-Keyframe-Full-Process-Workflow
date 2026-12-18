import bpy
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\星环舞台_lookdev.blend")
scene=bpy.context.scene
scene.render.resolution_percentage=30
meshes=[o for o in scene.objects if o.name.endswith("_mesh")]
lead=meshes[0]
vg=lead.vertex_groups["mmd_edge_scale"]
vals=set()
idx=vg.index
n=0
for v in lead.data.vertices:
    for g in v.groups:
        if g.group==idx:
            vals.add(round(g.weight,3)); n+=1
print("EDGE weights",len(vals),sorted(vals)[:10], "verts with weight",n,"/",len(lead.data.vertices))
for mat in lead.data.materials:
    if not mat or not mat.node_tree: continue
    t=mat.node_tree.nodes.get("mmd_base_tex")
    if not t: continue
    img=t.image
    print("MAT",mat.name,"alpha",mat.mmd_material.alpha,"img",img.name if img else None,"depth",img.depth if img else None,"channels",img.channels if img else None,"alpha_mode",img.alpha_mode if img else None,"packed",bool(img.packed_file) if img else None,"size",tuple(img.size) if img else None)
