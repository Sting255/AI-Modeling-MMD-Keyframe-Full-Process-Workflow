import bpy, numpy as np
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\场景.blend")
for o in [x for x in bpy.data.objects if x.name.endswith("_mesh")]:
    me=o.data
    print("OBJ",o.name)
    uvl=me.uv_layers["UVMap"]
    for i,m in enumerate(me.materials):
        if "发" not in m.name: continue
        t=m.node_tree.nodes.get("mmd_base_tex")
        img=t.image if t else None
        if not img: 
            print("  ",repr(m.name),"no img"); continue
        W,H=img.size
        px=np.empty(W*H*4,dtype=np.float32); img.pixels.foreach_get(px)
        a=px.reshape(H,W,4)[...,3]
        faces=[p for p in me.polygons if p.material_index==i]
        hit=0
        for p in faces:
            for li in p.loop_indices:
                u,v=uvl.data[li].uv
                if a[int(v*H)%H,int(u*W)%W]>0.3: hit+=1; break
        print("  slot",i,repr(m.name),"img",img.name,"amode",img.alpha_mode,"faces",len(faces),"alphafaces",hit,"matalpha",m.mmd_material.alpha)
