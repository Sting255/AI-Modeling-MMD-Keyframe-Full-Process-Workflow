import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

sys.dont_write_bytecode = True
tools = Path(__file__).resolve().parent
base = tools.parent / "制作"
out = base / "原生60帧/最终交付/HJT"
sys.path[:0] = [str(out), str(tools)]
import hjt_shaders
from hjt_shaders import gamedata
from hjt_shaders.profiles import zzz
from native_cloth import Corrector

assert not bpy.app.online_access
scene = bpy.context.scene
actors = [obj for obj in scene.objects if obj.type == "MESH" and obj.data.shape_keys and len(obj.data.shape_keys.key_blocks) > 50]
report = dict(blender=bpy.app.version_string, plugin=hjt_shaders.bl_info["version"],
              cameras=[obj.name for obj in scene.objects if obj.type == "CAMERA"],
              jsons=[str(item) for item in (base / "模型").rglob("*.json")], models=[])


def record():
    (out / "probe.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
    print(str(report)[:800], flush=True)


for obj in actors:
    mesh = obj.data
    report["models"].append(dict(name=obj.name, slots=len(mesh.materials), keys=len(mesh.shape_keys.key_blocks),
                                 uv=len(mesh.uv_layers), colors=len(mesh.color_attributes), vertices=len(mesh.vertices)))
record()
hjt_shaders.register()
report.update(ready=gamedata.ready(zzz.ID), registered=hasattr(scene, "hjt_shaders"))
record()
zzz.run("build_groups.py")
report["groups"] = {group.name: len(group.nodes) for group in bpy.data.node_groups if group.name.startswith("ZZZ ")}
record()
actor = min(actors, key=lambda obj: len(obj.data.materials))
solver = Corrector(actor)
scene.frame_set(1800)
graph = bpy.context.evaluated_depsgraph_get()
solver.prime(actor.evaluated_get(graph).data, graph)
scene.frame_set(1801)
graph = bpy.context.evaluated_depsgraph_get()
evaluated = actor.evaluated_get(graph)
mesh = bpy.data.meshes.new_from_object(evaluated, preserve_all_data_layers=True, depsgraph=graph)
coords = np.empty((len(mesh.vertices), 3), "f")
mesh.vertices.foreach_get("co", coords.ravel())
original = coords.copy()
normals = np.empty_like(coords)
mesh.vertices.foreach_get("normal", normals.ravel())
solver.apply(coords, graph, normals)
mesh.vertices.foreach_set("co", coords.ravel())
mesh.update()
report.update(frame=1801, actor=actor.name, corrected=int((np.linalg.norm(coords-original, axis=1)>1e-6).sum()),
              source_keys=len(actor.data.shape_keys.key_blocks), baked_keys=bool(mesh.shape_keys))
sample = bpy.data.objects.new("Sample", mesh)
sample.matrix_world = evaluated.matrix_world.copy()
for obj in scene.objects:
    if obj.type != "CAMERA":
        obj.hide_render = True
scene.collection.objects.link(sample)
record()
textures = 0
for index, source in enumerate(list(mesh.materials)):
    texture = source.node_tree.nodes.get("mmd_base_tex")
    material = bpy.data.materials.new("Sample " + source.name)
    material.use_nodes = True
    mesh.materials[index] = material
    tree = material.node_tree
    tree.nodes.clear()
    new = tree.nodes.new
    link = tree.links.new
    dot = new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    dot.inputs[1].default_value = (-0.40, -0.76, 0.51)
    link(new("ShaderNodeNewGeometry").outputs["Normal"], dot.inputs[0])
    bands = new("ShaderNodeGroup")
    bands.node_tree = bpy.data.node_groups["ZZZ Toon Bands"]
    link(dot.outputs["Value"], bands.inputs["X"])
    bands.inputs["Smoothness"].default_value = .12
    lit = new("ShaderNodeMath")
    lit.operation = "ADD"
    link(bands.outputs["Lit"], lit.inputs[0])
    link(bands.outputs["Front"], lit.inputs[1])
    tint = new("ShaderNodeMixRGB")
    tint.inputs[1].default_value = (.83, .69, .71, 1) if "颜" in source.name else (.54, .51, .68, 1)
    tint.inputs[2].default_value = (1.06, 1.01, .99, 1)
    link(lit.outputs[0], tint.inputs[0])
    color = new("ShaderNodeMixRGB")
    color.blend_type = "MULTIPLY"
    color.inputs[0].default_value = 1
    link(tint.outputs[0], color.inputs[1])
    color.inputs[2].default_value = source.diffuse_color
    mix = new("ShaderNodeMixShader")
    mix.inputs[0].default_value = 0 if not texture else source.diffuse_color[3]
    if texture and texture.image:
        textures += 1
        tex = new("ShaderNodeTexImage")
        tex.image = texture.image
        uvmap = new("ShaderNodeUVMap")
        uvmap.uv_map = "UVMap"
        link(uvmap.outputs[0], tex.inputs[0])
        link(tex.outputs["Color"], color.inputs[2])
        link(tex.outputs["Alpha"], mix.inputs[0])
    emission = new("ShaderNodeEmission")
    link(color.outputs[0], emission.inputs[0])
    link(new("ShaderNodeBsdfTransparent").outputs[0], mix.inputs[1])
    link(emission.outputs[0], mix.inputs[2])
    link(mix.outputs[0], new("ShaderNodeOutputMaterial").inputs[0])
camera = bpy.data.objects.new("Portrait", bpy.data.cameras.new("Portrait"))
scene.collection.objects.link(camera)
scene.camera = camera
center = sample.matrix_world @ Vector(coords.mean(axis=0))
center.z = max((sample.matrix_world @ Vector(corner)).z for corner in sample.bound_box) - .48
camera.location = center + Vector((0, -2.15, 0))
camera.rotation_euler = (center-camera.location).to_track_quat("-Z", "Y").to_euler()
camera.data.lens = 61
scene.world = bpy.data.worlds.new("Test")
scene.world.color = (.13, .10, .19)
scene.use_nodes = False
scene.render.use_compositing = False
scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x = 960
scene.render.resolution_y = 960
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.filepath = str(out / "bands.png")
scene.view_settings.view_transform = "Standard"
report["textures"] = textures
record()
bpy.ops.render.render(write_still=True)
hjt_shaders.unregister()
