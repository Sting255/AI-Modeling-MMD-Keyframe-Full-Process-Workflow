import bpy, numpy as np
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\星环舞台_lookdev.blend")
o=[x for x in bpy.data.objects if x.name.endswith("_mesh")][0]
me=o.data
names=[m.name.split(".")[0] for m in me.materials]
fa=[i for i,n in enumerate(names) if n=="发+"]
img=bpy.data.images["发+.png"]
W,H=img.size
px=np.array(img.pixels[:],dtype=np.float32).reshape(H,W,4)
uvl=me.uv_layers["UVMap"]
hit=0; tot=0
for p in me.polygons:
    if p.material_index not in fa: continue
    tot+=1
    amax=0
    for li in p.loop_indices:
        u,v=uvl.data[li].uv
        amax=max(amax,px[int(v*H)%H,int(u*W)%W,3])
    if amax>0.3: hit+=1
print("发+ faces",tot,"with alpha",hit)
# what do those faces look like? print uv bbox of alpha faces
