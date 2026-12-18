import bpy
from mathutils import Vector
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\星环舞台_lookdev.blend")
scene=bpy.context.scene
scene.cycles.samples=8
scene.render.resolution_x=640; scene.render.resolution_y=480
cam=bpy.data.cameras.new("face"); cam.lens=85; cam.clip_start=.01
co=bpy.data.objects.new("facecam",cam); scene.collection.objects.link(co)
co.location=(0,-2.4,1.18)
co.rotation_euler=(Vector((0,-.78,1.15))-co.location).to_track_quat('-Z','Y').to_euler()
scene.camera=co
o=[x for x in bpy.data.objects if x.name.endswith("_mesh")][0]
names=[m.name.split(".")[0] for m in o.data.materials]
fa=[m for m in o.data.materials if m.name.split(".")[0]=="发+"]
hair=[m for m in o.data.materials if m.name.split(".")[0]=="发"]
print("FA slots",[i for i,n in enumerate(names) if n=="发+"])
print("HAIR slots",[i for i,n in enumerate(names) if n=="发"])
for m in fa+hair:
    print("MAT",m.name,"blend",getattr(m,'blend_method',None),"surface_render",getattr(m,'surface_render_method',None),"use_backface",m.use_backface_culling,"show_backface",m.show_transparent_back)
    t=m.node_tree
    for n in t.nodes:
        if n.bl_idname in ("ShaderNodeBsdfTransparent","ShaderNodeMixShader","ShaderNodeMath","ShaderNodeEmission"):
            print("   ",n.bl_idname,n.name,[(i.name,i.is_linked,getattr(i,'default_value',None) if not hasattr(getattr(i,'default_value',None),'__len__') else tuple(i.default_value)) for i in n.inputs])
# does 发 use geometry? check its own transparent bounces
scene.cycles.transparent_max_bounces=64
print("bounces",scene.cycles.transparent_max_bounces)
