import bpy
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\场景.blend")
o=[x for x in bpy.data.objects if x.name.endswith("_mesh")][0]
m=[x for x in o.data.materials if x.name=="发+"][0]
g=m.node_tree.nodes.get("mmd_tex_uv")
t=g.node_tree
for n in t.nodes:
    print("NODE",n.bl_idname,n.name)
    if n.bl_idname=="ShaderNodeUVMap": print("   uvm",n.uv_map)
    if n.bl_idname=="ShaderNodeMapping": print("   mapping",[tuple(v) for v in n.inputs[0].default_value] if not n.inputs[0].is_linked else "linked", n.vector_type)
for l in t.links: print("LINK",l.from_node.name,"->",l.to_node.name,l.from_socket.name,l.to_socket.name)
print("group inputs",[(i.name,i.in_out) for i in t.interface.items_tree])
# per-face uv layer usage: compare UV0 vs UV1 coverage for 发+ faces
import numpy as np
me=o.data
idx=[i for i,mm in enumerate(me.materials) if mm.name=="发+"][0]
polys=[p for p in me.polygons if p.material_index==idx]
print("faces",len(polys))
uvs=me.uv_layers
for layer in uvs:
    xs=[];ys=[]
    for p in polys[:2000]:
        for li in p.loop_indices:
            uv=layer.data[li].uv; xs.append(uv[0]); ys.append(uv[1])
    print("LAYER",layer.name,"range",round(min(xs),3),round(max(xs),3),round(min(ys),3),round(max(ys),3))
