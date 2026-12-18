import bpy, math
from mathutils import Vector
scene=bpy.context.scene
bpy.ops.wm.open_mainfile(filepath=r'E:\MMD\制作\场景.blend')
scene=bpy.context.scene
for obj in list(scene.objects):
 if obj.name in {'Cube','Light','Camera'}:
  bpy.data.objects.remove(obj,do_unlink=True)
for obj in scene.objects:
 if obj.type=='MESH' and not obj.name.endswith('_mesh'):
  obj.hide_render=True
roots=[bpy.data.objects.get(n) for n in ('德蕾琪娜皮肤','艾尔妲皮肤','林德薇恩皮肤')]
for root,x in zip(roots,(0.0,-1.35,1.35)):
 root.location.x=x
 root.location.y=0.0
 root.rotation_euler.z=0.0
# materials
def mat(name,color,metal=0.0,rough=.4,emission=None,strength=0):
 m=bpy.data.materials.new(name);m.diffuse_color=(*color,1);m.use_nodes=True
 p=m.node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=(*color,1);p.inputs['Metallic'].default_value=metal;p.inputs['Roughness'].default_value=rough
 if emission:
  p.inputs['Emission Color'].default_value=(*emission,1);p.inputs['Emission Strength'].default_value=strength
 return m
floor=mat('舞台｜午夜蓝',(0.012,.022,.052),.4,.34)
stage=mat('舞台｜深蓝银',(0.035,.06,.11),.68,.26)
blue=mat('灯环｜冰蓝',(.03,.2,.34),.3,.28,(.025,.35,.8),2.4)
gold=mat('灯环｜淡金',(.35,.22,.055),.4,.3,(.7,.28,.025),1.4)
pink=mat('灯环｜玫瑰',(.3,.035,.13),.3,.28,(.7,.02,.16),1.8)
# floor
def cylinder(name,radius,depth,z,material,vertices=128):
 bpy.ops.mesh.primitive_cylinder_add(vertices=vertices,radius=radius,depth=depth,location=(0,0,z));o=bpy.context.object;o.name=name;o.data.materials.append(material)
 bevel=o.modifiers.new('软化台沿','BEVEL');bevel.width=.055;bevel.segments=3;o.modifiers.new('台沿法线','WEIGHTED_NORMAL')
 return o
cylinder('圆形舞台｜主台',2.8,.14,-.11,stage)
# subtle platform lip
cylinder('圆形舞台｜外圈',2.9,.045,-.17,blue)
# floor plane behind
tile=3.4
bpy.ops.mesh.primitive_plane_add(size=200,location=(0,0,-.2));bpy.context.object.name='无限深色地面';bpy.context.object.data.materials.append(floor)
def torus(name,radius,minor,material,z=-.026):
 bpy.ops.mesh.primitive_torus_add(major_radius=radius,minor_radius=minor,major_segments=160,minor_segments=12,location=(0,0,z));o=bpy.context.object;o.name=name;o.data.materials.append(material)
 torus_bevel=o.modifiers.new('柔化边线','WEIGHTED_NORMAL');return o
torus('蓝色引导线',2.16,.014,blue)
torus('暖色舞台环',2.73,.009,gold)
torus('内侧刻度环',1.78,.006,pink,-.025)
# circular edge marks
for i in range(48):
 a=2*math.pi*i/48
 bpy.ops.mesh.primitive_cube_add(size=1,location=(2.48*math.cos(a),2.48*math.sin(a),-.021))
 o=bpy.context.object;o.name='台面刻度';o.dimensions=(.024,.12,.006);o.rotation_euler.z=a;o.data.materials.append(gold if i%4==0 else blue);bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
# camera
bpy.ops.object.camera_add(location=(0,-7,1.58));camera=bpy.context.object;camera.name='Camera｜正面全景';target=Vector((0,0,.94));camera.rotation_euler=(target-camera.location).to_track_quat('-Z','Y').to_euler();camera.data.type='ORTHO';camera.data.ortho_scale=5.05;scene.camera=camera
# lighting
def area(name,location,power,color,size,target,shape='DISK',size_y=None):
 bpy.ops.object.light_add(type='AREA',location=location);o=bpy.context.object;o.name=name;o.data.energy=power;o.data.color=color;o.data.shape=shape;o.data.size=size
 if size_y is not None and shape=='RECTANGLE':o.data.size_y=size_y
 o.rotation_euler=(Vector(target)-o.location).to_track_quat('-Z','Y').to_euler();return o
area('柔和主光',(-3,-4,5),680,(.76,.85,1),4,(0,0,1))
area('正面补光',(3,-3,3),460,(1,.67,.56),3,(0,0,1))
area('冷色轮廓光',(0,2.6,4),820,(.2,.55,1),3,(0,0,1))
area('顶光',(0,0,5),400,(1,.84,.66),3,(0,0,0))
world=bpy.data.worlds.new('午夜蓝背景') if not bpy.data.worlds else bpy.data.worlds[0];scene.world=world;world.use_nodes=True;world.node_tree.nodes['Background'].inputs['Color'].default_value=(.008,.014,.032,1);world.node_tree.nodes['Background'].inputs['Strength'].default_value=.28
scene.render.engine='BLENDER_EEVEE'
scene.eevee.taa_render_samples=48
scene.render.resolution_x=1100;scene.render.resolution_y=619;scene.render.resolution_percentage=100
scene.render.image_settings.file_format='PNG';scene.render.filepath=r'E:\MMD\制作\预演_正面.png'
scene.frame_start=1;scene.frame_end=1800;scene.render.fps=30;scene.render.fps_base=1.0
scene.view_settings.view_transform='AgX'
scene.render.image_settings.color_mode='RGBA'
bpy.context.view_layer.objects.active=roots[0];roots[0].select_set(True)
bpy.ops.wm.save_as_mainfile(filepath=r'E:\MMD\制作\第一幕预演.blend')
bpy.ops.render.render(write_still=True)
