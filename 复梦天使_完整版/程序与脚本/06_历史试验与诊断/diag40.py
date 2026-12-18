import bpy, numpy as np
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\场景.blend")
o=[x for x in bpy.data.objects if x.name.endswith("_mesh")][0]
me=o.data
uvl=me.uv_layers["UVMap"]
# how many faces have alpha content per STRAIGHT-alpha material
for i,m in enumerate(me.materials):
    t=m.node_tree.nodes.get("mmd_base_tex")
    if not t or not t.image or t.image.alpha_mode=="NONE": continue
    img=t.image; W,H=img.size
    px=np.empty(W*H*4,dtype=np.float32); img.pixels.foreach_get(px)
    a=px.reshape(H,W,4)[...,3]
    faces=[p for p in me.polygons if p.material_index==i]
    hit=0
    for p in faces:
        for li in p.loop_indices:
            u,v=uvl.data[li].uv
            if a[int(v*H)%H,int(u*W)%W]>0.3: hit+=1; break
    print("MAT",repr(m.name),"faces",len(faces),"alpha faces",hit)
print("UV layers",[u.name for u in me.uv_layers])
