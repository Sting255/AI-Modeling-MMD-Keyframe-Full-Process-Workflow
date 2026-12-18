import bpy, numpy as np
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\星环舞台_lookdev.blend")
o=[x for x in bpy.data.objects if x.name.endswith("_mesh")][0]
me=o.data
names=[m.name.split(".")[0] for m in me.materials]
fa=[i for i,n in enumerate(names) if n=="发+"]
hair=[i for i,n in enumerate(names) if n=="发"]
# sample: for each 发+ face, compute its UV centroid and look up alpha in 发+.png
img=bpy.data.images["发+.png"]
W,H=img.size
px=np.array(img.pixels[:],dtype=np.float32).reshape(H,W,4)
uvl=me.uv_layers["UVMap"]
vals=[]
for p in me.polygons:
    if p.material_index in fa:
        u=sum(uvl.data[li].uv[0] for li in p.loop_indices)/len(p.loop_indices)
        v=sum(uvl.data[li].uv[1] for li in p.loop_indices)/len(p.loop_indices)
        vals.append(px[int(v*H)%H,int(u*W)%W,3])
vals=np.array(vals)
print("发+ face alpha: mean",round(float(vals.mean()),3),"frac>0.5",round(float((vals>0.5).mean()),3))
# 发 material: its own alpha chain
h=me.materials[hair[0]]
t=h.node_tree
mixn=[n for n in t.nodes if n.bl_idname=="ShaderNodeMixShader"][0]
src=mixn.inputs[0].links[0].from_node
print("发 alpha source",src.bl_idname,src.name)
tex=t.nodes.get("mmd_base_tex")
print("发 image",tex.image.name,"alpha_mode",tex.image.alpha_mode,"size",tuple(tex.image.size))
himg=tex.image
hpx=np.array(himg.pixels[:],dtype=np.float32).reshape(himg.size[1],himg.size[0],4)
print("发 image alpha stats min",hpx[...,3].min(),"max",hpx[...,3].max())
vals2=[]
for p in me.polygons:
    if p.material_index in hair:
        u=sum(uvl.data[li].uv[0] for li in p.loop_indices)/len(p.loop_indices)
        v=sum(uvl.data[li].uv[1] for li in p.loop_indices)/len(p.loop_indices)
        vals2.append(hpx[int(v*himg.size[1])%himg.size[1],int(u*himg.size[0])%himg.size[0],3])
vals2=np.array(vals2)
print("发 face alpha: mean",round(float(vals2.mean()),3),"frac>0.5",round(float((vals2>0.5).mean()),3))
