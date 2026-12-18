import bpy
from mathutils import Vector
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\星环舞台_lookdev.blend")
scene=bpy.context.scene
meshes=[o for o in scene.objects if o.name.endswith("_mesh")]
lead=meshes[0]
cam=bpy.data.cameras.new("face"); cam.lens=85; cam.clip_start=.01
co=bpy.data.objects.new("facecam",cam); scene.collection.objects.link(co)
co.location=(0,-2.4,1.18)
co.rotation_euler=(Vector((0,-.78,1.15))-co.location).to_track_quat('-Z','Y').to_euler()
scene.camera=co
scene.cycles.samples=24
scene.render.resolution_x=900; scene.render.resolution_y=675
# hide eyeshadow layer by removing faces with that material
for o in meshes:
    idx=[i for i,m in enumerate(o.data.materials) if m and m.name.split(".")[0]=="目影"]
    if idx:
        import bmesh
        bm=bmesh.new(); bm.from_mesh(o.data)
        dele=[f for f in bm.faces if f.material_index in idx]
        bmesh.ops.delete(bm,geom=dele,context='FACES')
        bm.to_mesh(o.data); bm.free()
scene.render.filepath=r"E:\MMD\制作\diag_face_noeyeshadow.png"
bpy.ops.render.render(write_still=True)
