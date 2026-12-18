import bpy, time
from mathutils import Vector
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\星环舞台_lookdev.blend")
scene=bpy.context.scene
scene.cycles.samples=20
scene.cycles.transparent_max_bounces=48
scene.cycles.use_adaptive_sampling=False
cam=bpy.data.cameras.new("face"); cam.lens=85; cam.clip_start=.01
co=bpy.data.objects.new("facecam",cam); scene.collection.objects.link(co)
co.location=(0,-2.4,1.18)
co.rotation_euler=(Vector((0,-.78,1.15))-co.location).to_track_quat('-Z','Y').to_euler()
scene.camera=co
scene.render.filepath=r"E:\MMD\制作\diag_face_s20.png"
t=time.time(); bpy.ops.render.render(write_still=True); print("TIMEFACE",round(time.time()-t,2))
scene.camera=bpy.data.objects["镜头 A · 星环全景"]
scene.render.filepath=r"E:\MMD\制作\diag_wide_s20.png"
t=time.time(); bpy.ops.render.render(write_still=True); print("TIMEWIDE",round(time.time()-t,2))
