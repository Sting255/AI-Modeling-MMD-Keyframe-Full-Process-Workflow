import bpy, bmesh
from mathutils import Vector
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\星环舞台_lookdev.blend")
scene=bpy.context.scene
scene.cycles.transparent_max_bounces=48
cam=bpy.data.cameras.new("face"); cam.lens=85; cam.clip_start=.01
co=bpy.data.objects.new("facecam",cam); scene.collection.objects.link(co)
co.location=(0,-2.4,1.18)
co.rotation_euler=(Vector((0,-.78,1.15))-co.location).to_track_quat('-Z','Y').to_euler()
scene.camera=co
scene.render.resolution_x=900; scene.render.resolution_y=675
meshes=[o for o in scene.objects if o.name.endswith("_mesh")]
lead=meshes[0]
for m in lead.data.materials:
    if m and m.name.split(".")[0] in ("发+","目光2"):
        print("MAT",m.name,"alpha",m.mmd_material.alpha)
scene.cycles.samples=128
scene.render.filepath=r"E:\MMD\制作\diag_face_s128.png"
bpy.ops.render.render(write_still=True)
# hide 发+ faces
for o in meshes:
    idx=[i for i,m in enumerate(o.data.materials) if m and m.name.split(".")[0]=="发+"]
    if idx:
        bm=bmesh.new(); bm.from_mesh(o.data)
        dele=[f for f in bm.faces if f.material_index in idx]
        print("REMOVE",o.name,len(dele))
        bmesh.ops.delete(bm,geom=dele,context='FACES')
        bm.to_mesh(o.data); bm.free()
scene.cycles.samples=24
scene.render.filepath=r"E:\MMD\制作\diag_face_nofa.png"
bpy.ops.render.render(write_still=True)
