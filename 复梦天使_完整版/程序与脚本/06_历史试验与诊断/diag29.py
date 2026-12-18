import bpy, collections
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\星环舞台_lookdev.blend")
o=[x for x in bpy.data.objects if x.name.endswith("_mesh")][0]
me=o.data
cnt=collections.Counter(p.material_index for p in me.polygons)
for i,m in enumerate(me.materials):
    n=m.name
    base=n.split(".")[0]
    if base in ("发","发+") or n.startswith("线稿 · 发"):
        print("slot",i,repr(n),"polys",cnt.get(i,0))
print("---原始---")
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\场景.blend")
o2=[x for x in bpy.data.objects if x.name.endswith("_mesh")][0]
me2=o2.data
cnt2=collections.Counter(p.material_index for p in me2.polygons)
for i,m in enumerate(me2.materials):
    print("orig slot",i,repr(m.name),"polys",cnt2.get(i,0))
