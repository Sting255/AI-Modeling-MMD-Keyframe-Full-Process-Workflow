import bpy, numpy as np
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\场景.blend")
o=[x for x in bpy.data.objects if x.name.endswith("_mesh") and "艾尔妲" in x.name][0]
me=o.data
uvl=me.uv_layers["UVMap"]
for i,m in enumerate(me.materials):
    if not m.name.startswith(("前发","后发")): continue
    t=m.node_tree.nodes.get("mmd_base_tex")
    img=t.image
    W,H=img.size
    px=np.array(img.pixels[:],dtype=np.float32).reshape(H,W,4)
    a=px[...,3]
    faces=[p for p in me.polygons if p.material_index==i]
    hit=0
    for p in faces:
        for li in p.loop_indices:
            u,v=uvl.data[li].uv
            if a[int(v*H)%H,int(u*W)%W]>0.3: hit+=1; break
    print("MAT",repr(m.name),"img",img.name,"amode",img.alpha_mode,"faces",len(faces),"alpha faces",hit,"img alpha mean",round(float(a.mean()),4))
    print("    all mats:",[ (j,repr(mm.name)) for j,mm in enumerate(me.materials) if "发" in mm.name])
