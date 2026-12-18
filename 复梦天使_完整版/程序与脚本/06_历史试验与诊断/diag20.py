import bpy, collections
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\星环舞台_lookdev.blend")
for o in [x for x in bpy.data.objects if x.name.endswith("_mesh")]:
    me=o.data
    print("OBJ",o.name,"slots",len(me.materials))
    cnt=collections.Counter(p.material_index for p in me.polygons)
    for i,m in enumerate(me.materials):
        n=m.name.split(".")[0]
        if n in ("发","发+","颜","衣"):
            t=m.node_tree.nodes.get("mmd_base_tex")
            uv=[x for x in m.node_tree.nodes if x.bl_idname=="ShaderNodeUVMap"]
            grp=m.node_tree.nodes.get("mmd_tex_uv")
            uvn=None
            if grp:
                for x in grp.node_tree.nodes:
                    if x.bl_idname=="ShaderNodeUVMap": uvn=x.uv_map
            print("  slot",i,n,"polys",cnt.get(i,0),"img",t.image.name if t and t.image else None,"amode",t.image.alpha_mode if t and t.image else None,"matalpha",m.mmd_material.alpha,"uvnode",uvn)
