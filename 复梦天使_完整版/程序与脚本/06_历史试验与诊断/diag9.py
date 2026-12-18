import bpy
from mathutils import Vector
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\星环舞台_lookdev.blend")
scene=bpy.context.scene
scene.cycles.samples=24
scene.render.resolution_x=1200; scene.render.resolution_y=900
scene.render.resolution_percentage=100
meshes=[o for o in scene.objects if o.name.endswith("_mesh")]
lead=meshes[0]
cam=bpy.data.cameras.new("face"); cam.lens=85; cam.clip_start=.01
co=bpy.data.objects.new("facecam",cam); scene.collection.objects.link(co)
co.location=(0,-2.4,1.18)
co.rotation_euler=(Vector((0,-.78,1.15))-co.location).to_track_quat('-Z','Y').to_euler()
scene.camera=co
scene.render.filepath=r"E:\MMD\制作\diag_face_ink.png"
bpy.ops.render.render(write_still=True)
for o in meshes:
    for m in o.modifiers:
        if m.type=='SOLIDIFY': m.show_render=False
scene.render.filepath=r"E:\MMD\制作\diag_face_noink.png"
bpy.ops.render.render(write_still=True)
