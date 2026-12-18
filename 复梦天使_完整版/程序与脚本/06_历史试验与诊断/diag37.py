import bpy, numpy as np
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\场景.blend")
for o in [x for x in bpy.data.objects if x.name.endswith("_mesh")]:
    me=o.data
    print("OBJ",o.name)
    for i,m in enumerate(me.materials):
        t=m.node_tree.nodes.get("mmd_base_tex")
        if t and t.image and t.image.alpha_mode!="NONE":
            cnt=sum(1 for p in me.polygons if p.material_index==i)
            print("   slot",i,repr(m.name),"img",t.image.name,"amode",t.image.alpha_mode,"faces",cnt,"matalpha",m.mmd_material.alpha)
