import math
import random
import sys
from pathlib import Path

import bpy
from mathutils import Vector, Quaternion
from math import sin, cos, pi, radians

folder = Path(__file__).resolve().parents[1] / '制作'
bpy.ops.wm.open_mainfile(filepath=str(folder / '场景.blend'))
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 6
scene.cycles.use_denoising = False
scene.cycles.max_bounces = 1
scene.cycles.diffuse_bounces = 0
scene.cycles.glossy_bounces = 1
scene.cycles.transparent_max_bounces = 12
scene.render.threads_mode = 'FIXED'
scene.render.threads = 16
scene.render.resolution_x = 1920
scene.render.resolution_y = 1080
scene.render.resolution_percentage = 100
scene.render.fps = 30
scene.frame_end = 5723
scene.view_settings.view_transform = 'Standard'
scene.view_settings.look = 'None'
scene.world.node_tree.nodes['Background'].inputs[0].default_value = (.018,.025,.10,1)
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGB'
scene.render.use_persistent_data = True
bpy.context.preferences.filepaths.save_version = 0
for original in ['Camera','Light','Cube']:
    bpy.data.objects.remove(bpy.data.objects[original], do_unlink=True)

def collection(name):
    group = bpy.data.collections.new(name)
    scene.collection.children.link(group)
    return group

stage = collection('天球仪 · 舞台')
sky = collection('暮色 · 星幕')
shots = collection('镜头')

def add_object(group, name, data):
    obj = bpy.data.objects.new(name, data)
    group.objects.link(obj)
    return obj

def node(tree, node_type, pos_x, pos_y, **settings):
    item = tree.nodes.new('ShaderNode' + node_type)
    item.location = (pos_x,pos_y)
    for key,value in settings.items():
        setattr(item,key,value)
    return item

def connect(tree, socket, value):
    if isinstance(value,bpy.types.NodeSocket):
        tree.links.new(value,socket)
    else:
        socket.default_value = value

def mix(tree, mode, first, second, factor, pos_x, pos_y):
    mixer = node(tree,'MixRGB',pos_x,pos_y,blend_type=mode)
    for socket,value in zip(mixer.inputs, (factor,first,second)):
        connect(tree,socket,value)
    return mixer.outputs[0]

def ramp(tree, value, stops, pos_x, pos_y, interpolation='LINEAR'):
    item = node(tree,'ValToRGB',pos_x,pos_y)
    item.color_ramp.interpolation = interpolation
    colors = item.color_ramp.elements
    colors.remove(colors[1])
    for index,(position,color) in enumerate(stops):
        element = colors.new(position) if index else colors[0]
        element.position = position
        element.color = (*color,1)
    connect(tree,item.inputs[0],value)
    return item.outputs[0]

def surface(material, color, opacity=1):
    tree = material.node_tree
    emission = node(tree,'Emission',820,200)
    connect(tree,emission.inputs[0],color)
    result = emission.outputs[0]
    if opacity != 1:
        fade = node(tree,'MixShader',1030,200)
        connect(tree,fade.inputs[0],opacity)
        connect(tree,fade.inputs[1],node(tree,'BsdfTransparent',820,0).outputs[0])
        connect(tree,fade.inputs[2],result)
        result = fade.outputs[0]
    connect(tree,node(tree,'OutputMaterial',1250,200).inputs[0],result)
    material.cycles.emission_sampling = 'NONE'

def fresh(name):
    material = bpy.data.materials.new(name)
    material.node_tree.nodes.clear()
    return material

def luminous(name, rgb):
    material = fresh(name)
    surface(material,(*rgb,1))
    return material

def shade(material):
    tree = material.node_tree
    texture = tree.nodes.get('mmd_base_tex')
    mapping = tree.nodes.get('mmd_tex_uv')
    see_through = bool(texture) and texture.image.alpha_mode != 'NONE'
    for item in list(tree.nodes):
        if item not in (texture, mapping):
            tree.nodes.remove(item)
    category = material.name.split('.')[0]
    face = category in ('颜','脖','手','肌','肌上','肌下','肌2')
    detail = category.startswith(('目','眉','口','睫','二重','齿','舌'))
    hair = '发' in category and '饰' not in category
    if texture:
        texture.location = (-660,400)
        if mapping:
            mapping.location = (-960,400)
            for item in mapping.node_tree.nodes:
                if item.bl_idname == 'ShaderNodeUVMap':
                    item.uv_map = 'UVMap'
        color = texture.outputs[0]
    else:
        flat = node(tree,'RGB',-660,400)
        tint = material.mmd_material.diffuse_color
        flat.outputs[0].default_value = (tint[0],tint[1],tint[2],1)
        color = flat.outputs[0]
    if category == '目影':
        detail = False
        face = True
    if not detail:
        geometry = node(tree,'NewGeometry',-970,8)
        dot = node(tree,'VectorMath',-760,8,operation='DOT_PRODUCT')
        connect(tree,dot.inputs[0],geometry.outputs['Normal'])
        dot.inputs[1].default_value = (-.44,-.69,.58)
        shadow = (.95,.68,.69) if face else (.53,.50,.73)
        middle = (1.0,.89,.87) if face else (.82,.79,.98)
        light = (1.12,1.025,1.0) if hair else (1.12,1.045,1.015)
        bands = ramp(tree,dot.outputs['Value'],[(0,shadow),(.12,middle),(.55,light)],-520,0,'CONSTANT')
        color = mix(tree,'MULTIPLY',color,bands,1,-195,345)
        facing = node(tree,'LayerWeight',-480,-260).outputs['Facing']
        edge = ramp(tree,facing,[(.66,(0,0,0)),(.72,(1,1,1))],-220,-110)
        rim = (.34,.25,.18,1) if hair else (.11,.115,.18,1)
        if face:
            rim = (.07,.04,.03,1)
        color = mix(tree,'ADD',color,rim,edge,130,345)
    else:
        color = mix(tree,'MULTIPLY',color,(1.14,1.09,1.11,1),1,100,355)
    if texture and see_through:
        image = texture.image
        cut = node(tree,'Math',285,-175,operation='GREATER_THAN')
        connect(tree,cut.inputs[0],texture.outputs['Alpha'])
        cut.inputs[1].default_value = .5
        alpha = node(tree,'Math',470,-175,operation='MULTIPLY')
        connect(tree,alpha.inputs[0],cut.outputs[0])
    else:
        alpha = node(tree,'Math',285,-175,operation='MULTIPLY')
        connect(tree,alpha.inputs[0],texture.outputs['Alpha'] if texture else 1)
    alpha.inputs[1].default_value = material.mmd_material.alpha
    surface(material,color,alpha.outputs[0])

def prune_empty_layers(mesh):
    import bmesh
    import numpy as np
    layer = mesh.data.uv_layers['UVMap']
    doomed = []
    for material_index,material in enumerate(mesh.data.materials):
        if not material or material.mmd_material.alpha != 1:
            continue
        texture = material.node_tree.nodes.get('mmd_base_tex')
        if not texture or texture.image.alpha_mode == 'NONE':
            continue
        image = texture.image
        width,height = image.size
        pixels = np.empty(width*height*4,dtype=np.float32)
        image.pixels.foreach_get(pixels)
        alpha = pixels.reshape(height,width,4)[...,3]
        for face in mesh.data.polygons:
            if face.material_index != material_index:
                continue
            visible = False
            for loop in face.loop_indices:
                u,v = layer.data[loop].uv
                if alpha[int(v*height)%height,int(u*width)%width] > .3:
                    visible = True
                    break
            if not visible:
                doomed.append(face.index)
    if not doomed:
        return 0
    data = bmesh.new()
    data.from_mesh(mesh.data)
    data.faces.ensure_lookup_table()
    bmesh.ops.delete(data,geom=[data.faces[index] for index in doomed],context='FACES')
    data.to_mesh(mesh.data)
    data.free()
    return len(doomed)

def outline(material):
    source = material.node_tree.nodes.get('mmd_base_tex')
    image = source.image if source else None
    see_through = bool(image) and image.alpha_mode != 'NONE'
    if see_through or material.mmd_material.alpha != 1:
        return None
    line = fresh('线稿 · ' + material.name)
    tree = line.node_tree
    seen = node(tree,'NewGeometry',180,-120)
    invert = node(tree,'Math',430,-120,operation='SUBTRACT')
    invert.inputs[0].default_value = 1
    connect(tree,invert.inputs[1],seen.outputs['Backfacing'])
    opacity = invert.outputs[0]
    if material.mmd_material.alpha != 1:
        fade = node(tree,'Math',640,-120,operation='MULTIPLY')
        connect(tree,fade.inputs[0],opacity)
        fade.inputs[1].default_value = material.mmd_material.alpha
        opacity = fade.outputs[0]
    if see_through:
        sample = node(tree,'TexImage',180,-340)
        sample.image = image
        gate = node(tree,'Math',600,-340,operation='GREATER_THAN')
        connect(tree,gate.inputs[0],sample.outputs['Alpha'])
        gate.inputs[1].default_value = .5
        cut = node(tree,'Math',850,-240,operation='MULTIPLY')
        connect(tree,cut.inputs[0],opacity)
        connect(tree,cut.inputs[1],gate.outputs[0])
        opacity = cut.outputs[0]
    surface(line,(.042,.021,.069,1),invert.outputs[0])
    return line

cast = sorted([obj for obj in scene.objects if obj.name.endswith('_mesh')],key=lambda obj:obj.dimensions.z)
lead,right,left = cast
for mesh,(lateral,depth,angle) in zip(cast,[(0,-.78,0),(1.10,.43,-12),(-1.1,.57,12)]):
    root = mesh.parent.parent
    root.location = (lateral,depth,-min(pt[2] for pt in mesh.bound_box)+.001)
    root.rotation_euler.z = radians(angle)
    original = list(mesh.data.materials)
    for material in original:
        shade(material)
    pruned = prune_empty_layers(mesh)
    if pruned:
        print('剔除透明面',mesh.name,pruned)
    slots = []
    remap = []
    for index,material in enumerate(original):
        line = outline(material)
        if line:
            remap.append(len(slots))
            slots.append(material)
            slots.append(line)
        else:
            remap.append(len(slots))
            slots.append(material)
            slots.append(material)
    indices = [remap[face.material_index] for face in mesh.data.polygons]
    mesh.data.materials.clear()
    for slot in slots:
        mesh.data.materials.append(slot)
    mesh.data.polygons.foreach_set('material_index',indices)
    mesh.data.update()
    lines = mesh.modifiers.new('外轮廓 · 墨线','SOLIDIFY')
    lines.thickness = .0045
    lines.offset = 1
    lines.use_flip_normals = True
    lines.use_rim = False
    lines.material_offset = 1
    lines.vertex_group = 'mmd_edge_scale'

def polygon(group,name,points,faces,material):
    data = bpy.data.meshes.new(name)
    data.from_pydata(points,[],faces)
    data.materials.append(material)
    return add_object(group,name,data)

def line(name,paths,material,width,group=stage):
    data = bpy.data.curves.new(name,'CURVE')
    data.dimensions = '3D'
    data.bevel_depth = width
    data.bevel_resolution = 2
    data.materials.append(material)
    for path in paths:
        spline = data.splines.new('POLY')
        spline.points.add(len(path)-1)
        for point,position in zip(spline.points,path):
            point.co = (*position,1)
    return add_object(group,name,data)

def circle(radius,depth,height,vertical=True):
    points = []
    for step in range(257):
        angle = 2*pi*step/256
        shift = radius*sin(angle)
        points.append((radius*cos(angle),depth if vertical else depth+shift,height+shift if vertical else height))
    return points

def stars(name,coords,material,points=4):
    vertices,faces = [],[]
    for lateral,depth,height,size in coords:
        start = len(vertices)
        vertices.append((lateral,depth,height))
        for index in range(2*points):
            angle = index*pi/points
            radius = size*(.24 if index%2 else 1)
            vertices.append((lateral+cos(angle)*radius*.73,depth,height+sin(angle)*radius))
            faces.append((start,start+index+1,start+1+(index+1)%(2*points)))
    return polygon(sky,name,vertices,faces,material)

gold = luminous('香槟金',(3.7,1.73,.54))
brass = luminous('黄铜',(.66,.31,.115))
ice = luminous('星芒 · 月白',(1.8,3.1,5.3))
blue = luminous('星芒 · 矢车菊',(.15,.43,1.45))
violet = luminous('雾紫',(.18,.14,.47))
curtain = fresh('暮光渐层')
tree = curtain.node_tree
axis = node(tree,'SeparateXYZ',-620,100)
connect(tree,axis.inputs[0],node(tree,'TexCoord',-850,80).outputs[0])
twilight = ramp(tree,axis.outputs[2],[(0,(.10,.036,.18)),(.09,(.58,.218,.31)),(.18,(.19,.10,.42)),(.32,(.036,.066,.245)),(.51,(.006,.015,.083)),(.91,(.002,.002,.025))],-280,100,'EASE')
surface(curtain,twilight)
polygon(sky,'暮光天幕',[(-35,10,-1),(35,10,-1),(35,10,9),(-35,10,9)],[(0,1,2,3)],curtain)
random.seed(37)
for index,material in enumerate([ice,blue,gold]):
    positions = [(random.uniform(-13,13),random.uniform(4.6,9.6),random.uniform(.08,7),.004+random.random()**6*.055) for number in range(495)]
    stars('星尘',positions,material)

for radius,width,material in [(1.51,.008,gold),(1.565,.004,brass),(1.69,.0025,gold),(2.54,.004,blue),(2.61,.0035,violet)]:
    line('星轨',[circle(radius,2.8,.63)],material,width)
ticks = []
for index in range(120):
    angle = index*pi/60
    inner = 1.59 if index%5 else 1.53
    ticks.append([(radius*cos(angle),2.8,.63+radius*sin(angle)) for radius in (inner,1.65)])
line('天球刻度',ticks,brass,.0045)
stars('北辰',[(0,2.71,2.205,.16),(-1.37,2.71,1.42,.094),(1.37,2.71,1.42,.094)],gold)
for side in [-1,1]:
    for index,(lateral,height,size) in enumerate([(.60,2.33,.068),(1.12,2.02,.043),(1.90,1.47,.113),(2.25,.96,.076),(2.60,1.75,.148),(2.91,.69,.061),(3.28,1.35,.10),(3.66,2.2,.11)]):
        lateral *= side
        depth = 2.98 + .21*(index%3)
        line('悬星绳',[[(lateral,depth,height),(lateral,depth,5)]],brass,.002)
        line('菱形坠饰',[[(lateral+size*cos(angle),depth,height+size*1.72*sin(angle)) for angle in (0,pi/2,pi,1.5*pi,2*pi)]],gold,.004)
        stars('星芯',[(lateral,depth,height,size*.89),(lateral,depth,height+size*2.7,.027)],ice)
    paths = []
    for level in range(3):
        paths.append([(side*(.83+step*.019),3.68,.48+.052*level+.42*(step*.019-1.38)**2) for step in range(205)])
    line('弦光',paths,blue,.003)

floor = fresh('琉璃镜台')
tree = floor.node_tree
mirror = node(tree,'BsdfAnisotropic',100,40)
mirror.inputs['Roughness'].default_value = 0
mirror.inputs['Color'].default_value = (.14,.155,.24,1)
base = node(tree,'Emission',100,290)
base.inputs['Color'].default_value = (.023,.032,.093,1)
addition = node(tree,'AddShader',410,200)
connect(tree,addition.inputs[0],base.outputs[0])
connect(tree,addition.inputs[1],mirror.outputs[0])
connect(tree,node(tree,'OutputMaterial',670,200).inputs[0],addition.outputs[0])
floor.cycles.emission_sampling = 'NONE'
polygon(stage,'琉璃镜台',[(-30,-20,0),(30,-20,0),(30,10,0),(-30,10,0)],[(0,1,2,3)],floor)
for radius,width,material in [(1.88,.004,brass),(1.94,.002,gold),(2.8,.012,blue),(2.89,.004,ice),(3.45,.006,brass),(4.0,.01,blue),(4.14,.003,blue),(6.7,.016,violet)]:
    line('星盘',[circle(radius,0,.001,False)],material,width)

composite = bpy.data.node_groups.new('星辉','CompositorNodeTree')
scene.compositing_node_group = composite
composite.interface.new_socket(name='Image',in_out='OUTPUT',socket_type='NodeSocketColor')
layers = composite.nodes.new('CompositorNodeRLayers')
glow = composite.nodes.new('CompositorNodeGlare')
glow.location = (290,0)
glow.inputs['Type'].default_value = 'Fog Glow'
glow.inputs['Threshold'].default_value = 1.16
glow.inputs['Size'].default_value = .64
glow.inputs['Strength'].default_value = .68
output = composite.nodes.new('NodeGroupOutput')
output.location = (640,0)
composite.links.new(layers.outputs[0],glow.inputs[0])
composite.links.new(glow.outputs[0],output.inputs[0])

def create_camera(name,lens,position,target):
    data=bpy.data.cameras.new(name)
    data.lens=lens
    data.clip_start=.035
    data.clip_end=180
    data.dof.use_dof=True
    data.dof.aperture_fstop=9
    camera=add_object(shots,name,data)
    camera.location=position
    camera.rotation_euler=(Vector(target)-camera.location).to_track_quat('-Z','Y').to_euler()
    return camera

wide=create_camera('镜头 A · 星环全景',40,(0,-8.15,2.14),(0,.05,1.35))
portrait=create_camera('镜头 B · 德蕾琪娜主镜',62,(0,-4.35,1.17),(0,-.76,1.06))
scene.camera=wide
scene.frame_start=1
scene.frame_end=5723

# Stage, materials and cameras only.  The poses, expressions and shape keys stay
# at their imported values so a VMD can be applied on top without test data
# underneath it.  Test poses live in lookdev_test.py and write a separate file.
for obj in scene.objects:
    if obj.type == 'ARMATURE' and obj.animation_data:
        obj.animation_data_clear()
    if obj.type == 'MESH' and obj.data.shape_keys and obj.data.shape_keys.animation_data:
        obj.data.shape_keys.animation_data_clear()
bpy.ops.wm.save_as_mainfile(filepath=str(folder/'星环舞台.blend'))
print('saved clean stage project', folder/'星环舞台.blend')
