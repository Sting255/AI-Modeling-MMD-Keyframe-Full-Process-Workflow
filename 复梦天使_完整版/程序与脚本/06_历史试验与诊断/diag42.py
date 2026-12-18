import bpy, collections, numpy as np
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\复梦天使_舞台.blend")
o=[x for x in bpy.data.objects if x.name.endswith("_mesh") and "艾尔妲" in x.name][0]
me=o.data
cnt=collections.Counter(p.material_index for p in me.polygons)
print("OBJ",o.name,"polys",len(me.polygons))
for i,m in enumerate(me.materials):
    if "发" in m.name:
        t=m.node_tree.nodes.get("mmd_base_tex")
        print("  slot",i,repr(m.name),"polys",cnt.get(i,0),"img",t.image.name if t else None,"amode",t.image.alpha_mode if t else None)
# what did pruning remove? compare with source
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\场景.blend")
o2=[x for x in bpy.data.objects if x.name.endswith("_mesh") and "艾尔妲" in x.name][0]
me2=o2.data
cnt2=collections.Counter(p.material_index for p in me2.polygons)
print("SRC polys",len(me2.polygons))
for i,m in enumerate(me2.materials):
    if "发" in m.name: print("  src slot",i,repr(m.name),"polys",cnt2.get(i,0))
