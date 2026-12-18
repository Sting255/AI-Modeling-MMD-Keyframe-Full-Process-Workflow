"""三渲二渲染管线公共部分：场景设置、材质改造、描边、镜头、辉光。

starlight.py（星环舞台）与 stage.py（复梦天使舞台）共用。
"""
import math
from math import sin, cos, pi, radians
from pathlib import Path

import bpy
import bmesh
import numpy as np
from mathutils import Vector


def check_textures(folder):
    for image in bpy.data.images:
        if image.source != 'FILE' or image.packed_file:
            continue
        path = Path(bpy.path.abspath(image.filepath))
        if '模型' in path.parts:
            path = folder.joinpath(*path.parts[path.parts.index('模型'):])
        if not path.is_file():
            raise FileNotFoundError(f'{image.name}: {path}')
        relative = bpy.path.relpath(str(path))
        if image.filepath != relative:
            image.filepath = relative
            image.reload()
        if not all(image.size):
            raise ValueError(f'无法解码贴图 {path}')


def setup_scene(source):
    bpy.ops.wm.open_mainfile(filepath=str(source))
    check_textures(Path(source).parent)
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 16
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 1
    scene.cycles.diffuse_bounces = 0
    scene.cycles.glossy_bounces = 1
    scene.cycles.transparent_max_bounces = 24
    scene.cycles.use_adaptive_sampling = False
    scene.render.threads_mode = 'FIXED'
    scene.render.threads = 16
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.render.fps = 30
    scene.render.fps_base = 1
    scene.view_settings.view_transform = 'Standard'
    scene.view_settings.look = 'None'
    scene.world.node_tree.nodes['Background'].inputs[0].default_value = (.012, .008, .05, 1)
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.use_persistent_data = True
    bpy.context.preferences.filepaths.save_version = 0
    for original in ('Camera', 'Light', 'Cube'):
        if original in bpy.data.objects:
            bpy.data.objects.remove(bpy.data.objects[original], do_unlink=True)
    for obj in scene.objects:
        if not obj.name.endswith('_mesh'):
            obj.hide_render = True
    return scene


def collection(name):
    group = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(group)
    return group


def add_object(group, name, data):
    obj = bpy.data.objects.new(name, data)
    group.objects.link(obj)
    return obj


def node(tree, node_type, pos_x, pos_y, **settings):
    item = tree.nodes.new('ShaderNode' + node_type)
    item.location = (pos_x, pos_y)
    for key, value in settings.items():
        setattr(item, key, value)
    return item


def connect(tree, socket, value):
    if isinstance(value, bpy.types.NodeSocket):
        tree.links.new(value, socket)
    else:
        socket.default_value = value


def mix(tree, mode, first, second, factor, pos_x, pos_y):
    mixer = node(tree, 'MixRGB', pos_x, pos_y, blend_type=mode)
    for socket, value in zip(mixer.inputs, (factor, first, second)):
        connect(tree, socket, value)
    return mixer.outputs[0]


def ramp(tree, value, stops, pos_x, pos_y, interpolation='LINEAR'):
    item = node(tree, 'ValToRGB', pos_x, pos_y)
    item.color_ramp.interpolation = interpolation
    colors = item.color_ramp.elements
    colors.remove(colors[1])
    for index, (position, color) in enumerate(stops):
        element = colors.new(position) if index else colors[0]
        element.position = position
        element.color = (*color, 1)
    connect(tree, item.inputs[0], value)
    return item.outputs[0]


def surface(material, color, opacity=1):
    tree = material.node_tree
    emission = node(tree, 'Emission', 820, 200)
    connect(tree, emission.inputs[0], color)
    result = emission.outputs[0]
    if opacity != 1:
        fade = node(tree, 'MixShader', 1030, 200)
        connect(tree, fade.inputs[0], opacity)
        connect(tree, fade.inputs[1], node(tree, 'BsdfTransparent', 820, 0).outputs[0])
        connect(tree, fade.inputs[2], result)
        result = fade.outputs[0]
    connect(tree, node(tree, 'OutputMaterial', 1250, 200).inputs[0], result)
    material.cycles.emission_sampling = 'NONE'


def fresh(name):
    material = bpy.data.materials.new(name)
    material.node_tree.nodes.clear()
    return material


def luminous(name, rgb):
    material = fresh(name)
    material.diffuse_color = (*rgb, 1)
    surface(material, (*rgb, 1))
    return material


def shade(material):
    """把 MMD 材质改造成自发光三渲二：分档明暗 + 边缘光。"""
    tree = material.node_tree
    texture = tree.nodes.get('mmd_base_tex')
    mapping = tree.nodes.get('mmd_tex_uv')
    see_through = bool(texture) and texture.image.alpha_mode != 'NONE'
    for item in list(tree.nodes):
        if item not in (texture, mapping):
            tree.nodes.remove(item)
    category = material.name.split('.')[0]
    face = category in ('颜', '脖', '手', '肌', '肌上', '肌下', '肌2')
    detail = category.startswith(('目', '眉', '口', '睫', '二重', '齿', '舌'))
    hair = '发' in category and '饰' not in category
    if texture:
        texture.location = (-660, 400)
        if mapping:
            mapping.location = (-960, 400)
            for item in mapping.node_tree.nodes:
                if item.bl_idname == 'ShaderNodeUVMap':
                    item.uv_map = 'UVMap'
        color = texture.outputs[0]
    else:
        flat = node(tree, 'RGB', -660, 400)
        tint = material.mmd_material.diffuse_color
        flat.outputs[0].default_value = (tint[0], tint[1], tint[2], 1)
        color = flat.outputs[0]
    if category == '目影':
        detail = False
        face = True
    if not detail:
        geometry = node(tree, 'NewGeometry', -970, 8)
        dot = node(tree, 'VectorMath', -760, 8, operation='DOT_PRODUCT')
        connect(tree, dot.inputs[0], geometry.outputs['Normal'])
        dot.inputs[1].default_value = (-.44, -.69, .58)
        shadow = (.95, .68, .69) if face else (.53, .50, .73)
        middle = (1.0, .89, .87) if face else (.82, .79, .98)
        light = (1.12, 1.025, 1.0) if hair else (1.12, 1.045, 1.015)
        bands = ramp(tree, dot.outputs['Value'], [(0, shadow), (.12, middle), (.55, light)], -520, 0, 'CONSTANT')
        color = mix(tree, 'MULTIPLY', color, bands, 1, -195, 345)
        facing = node(tree, 'LayerWeight', -480, -260).outputs['Facing']
        edge = ramp(tree, facing, [(.66, (0, 0, 0)), (.72, (1, 1, 1))], -220, -110)
        rim = (.34, .25, .18, 1) if hair else (.11, .115, .18, 1)
        if face:
            rim = (.07, .04, .03, 1)
        color = mix(tree, 'ADD', color, rim, edge, 130, 345)
    else:
        color = mix(tree, 'MULTIPLY', color, (1.14, 1.09, 1.11, 1), 1, 100, 355)
    if texture and see_through:
        cut = node(tree, 'Math', 285, -175, operation='GREATER_THAN')
        connect(tree, cut.inputs[0], texture.outputs['Alpha'])
        cut.inputs[1].default_value = .5
        alpha = node(tree, 'Math', 470, -175, operation='MULTIPLY')
        connect(tree, alpha.inputs[0], cut.outputs[0])
    else:
        alpha = node(tree, 'Math', 285, -175, operation='MULTIPLY')
        connect(tree, alpha.inputs[0], texture.outputs['Alpha'] if texture else 1)
    alpha.inputs[1].default_value = material.mmd_material.alpha
    surface(material, color, alpha.outputs[0])


def prune_empty_layers(mesh):
    """剔除贴图上完全透明的叠加层。

    MMD 的发+/肌+ 等叠加层与本体共用顶点、几何完全重合，Cycles 会让它们挡住
    下层，所以按贴图 alpha 预先删掉空白面。
    """
    layer = mesh.data.uv_layers['UVMap']
    doomed = []
    for material_index, material in enumerate(mesh.data.materials):
        if not material:
            continue
        texture = material.node_tree.nodes.get('mmd_base_tex')
        if not texture or texture.image.alpha_mode == 'NONE':
            continue
        image = texture.image
        width, height = image.size
        pixels = np.empty(width * height * 4, dtype=np.float32)
        image.pixels.foreach_get(pixels)
        alpha = pixels.reshape(height, width, 4)[..., 3]
        for face in mesh.data.polygons:
            if face.material_index != material_index:
                continue
            visible = False
            for loop in face.loop_indices:
                u, v = layer.data[loop].uv
                if alpha[int(v * height) % height, int(u * width) % width] > .3:
                    visible = True
                    break
            if not visible:
                doomed.append(face.index)
    if not doomed:
        return 0
    data = bmesh.new()
    data.from_mesh(mesh.data)
    data.faces.ensure_lookup_table()
    bmesh.ops.delete(data, geom=[data.faces[index] for index in doomed], context='FACES')
    data.to_mesh(mesh.data)
    data.free()
    return len(doomed)


def outline(material):
    """给不透明材质配一个描边材质：壳的近侧面透明，远侧面墨色。"""
    source = material.node_tree.nodes.get('mmd_base_tex')
    image = source.image if source else None
    see_through = bool(image) and image.alpha_mode != 'NONE'
    if see_through or material.mmd_material.alpha != 1:
        return None
    line = fresh('线稿 · ' + material.name)
    line.use_backface_culling = True
    tree = line.node_tree
    seen = node(tree, 'NewGeometry', 180, -120)
    invert = node(tree, 'Math', 430, -120, operation='SUBTRACT')
    invert.inputs[0].default_value = 1
    connect(tree, invert.inputs[1], seen.outputs['Backfacing'])
    surface(line, (.042, .021, .069, 1), invert.outputs[0])
    return line


def prepare_cast(positions=((0, -.78, 0), (1.10, .43, -12), (-1.1, .57, 12))):
    """保持原有的中、右、左返回顺序，站位不受头饰高度影响。"""
    scene = bpy.context.scene
    cast = [scene.objects[name + '皮肤_mesh'] for name in ('德蕾琪娜', '林德薇恩', '艾尔妲')]
    for mesh, (lateral, depth, angle) in zip(cast, positions, strict=True):
        root = mesh.parent.parent
        root.location = (lateral, depth, -min(pt[2] for pt in mesh.bound_box) + .001)
        root.rotation_euler.z = radians(angle)
        original = list(mesh.data.materials)
        for material in original:
            shade(material)
        pruned = prune_empty_layers(mesh)
        if pruned:
            print('剔除透明面', mesh.name, pruned)
        slots = []
        remap = []
        for material in original:
            line = outline(material)
            remap.append(len(slots))
            slots.append(material)
            slots.append(line if line else material)
        indices = [remap[face.material_index] for face in mesh.data.polygons]
        mesh.data.materials.clear()
        for slot in slots:
            mesh.data.materials.append(slot)
        mesh.data.polygons.foreach_set('material_index', indices)
        mesh.data.update()
        lines = mesh.modifiers.new('外轮廓 · 墨线', 'SOLIDIFY')
        lines.thickness = .0045
        lines.offset = 1
        lines.use_flip_normals = True
        lines.use_rim = False
        lines.material_offset = 1
        lines.vertex_group = 'mmd_edge_scale'
        print('站位', root.name, tuple(root.location), angle)
    bpy.context.view_layer.update()
    return cast


def create_camera(name, lens, position, target, group, fstop=9):
    data = bpy.data.cameras.new(name)
    data.lens = lens
    data.sensor_fit = 'HORIZONTAL'
    data.sensor_width = 36
    data.clip_start = .035
    data.clip_end = 180
    data.dof.use_dof = True
    data.dof.aperture_fstop = fstop
    camera = add_object(group, name, data)
    camera.location = position
    camera.rotation_euler = (Vector(target) - camera.location).to_track_quat('-Z', 'Y').to_euler()
    return camera


def enable_glow(scene, threshold=1.16, size=.64, strength=.68):
    composite = bpy.data.node_groups.new('星辉', 'CompositorNodeTree')
    scene.compositing_node_group = composite
    composite.interface.new_socket(name='Image', in_out='OUTPUT', socket_type='NodeSocketColor')
    layers = composite.nodes.new('CompositorNodeRLayers')
    glow = composite.nodes.new('CompositorNodeGlare')
    glow.location = (290, 0)
    glow.inputs['Type'].default_value = 'Fog Glow'
    glow.inputs['Threshold'].default_value = threshold
    glow.inputs['Size'].default_value = size
    glow.inputs['Strength'].default_value = strength
    output = composite.nodes.new('NodeGroupOutput')
    output.location = (640, 0)
    composite.links.new(layers.outputs[0], glow.inputs[0])
    composite.links.new(glow.outputs[0], output.inputs[0])
