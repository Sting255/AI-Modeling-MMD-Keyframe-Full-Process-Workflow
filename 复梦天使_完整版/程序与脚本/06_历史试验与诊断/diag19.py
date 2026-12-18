import bpy, numpy as np
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\星环舞台_lookdev.blend")
o=[x for x in bpy.data.objects if x.name.endswith("_mesh")][0]
me=o.data
idx=[i for i,m in enumerate(me.materials) if m.name.split(".")[0]=="发+"][0]
img=bpy.data.images["发+.png"]
W,H=img.size
px=np.array(img.pixels[:],dtype=np.float32).reshape(H,W,4)
print("active render uv", me.uv_layers.active_render.name if me.uv_layers.active_render else None, "active", me.uv_layers.active.name)
for layer in me.uv_layers:
    al=[]; uvout=0
    for p in me.polygons:
        if p.material_index!=idx: continue
        for li in p.loop_indices:
            u,v=layer.data[li].uv
            if not (0<=u<=1 and 0<=v<=1): uvout+=1
            ui=int((u%1.0)*W); vi=int((v%1.0)*H)
            al.append(px[vi,ui,3])
    al=np.array(al)
    print("LAYER",layer.name,"loops",len(al),"outside01",uvout,"alpha mean",round(float(al.mean()),3),"frac a>0.5",round(float((al>0.5).mean()),3))
# world positions of 发+ faces vs 发 faces
import collections
zs=collections.defaultdict(list)
for p in me.polygons:
    n=me.materials[p.material_index].name.split(".")[0]
    if n in ("发","发+","颜"):
        c=o.matrix_world@p.center
        zs[n].append((c.x,c.y,c.z))
for k,v in zs.items():
    v=np.array(v); print("PART",k,len(v),"x",np.round(v[:,0].min(),2),np.round(v[:,0].max(),2),"y",np.round(v[:,1].min(),2),np.round(v[:,1].max(),2),"z",np.round(v[:,2].min(),2),np.round(v[:,2].max(),2))
