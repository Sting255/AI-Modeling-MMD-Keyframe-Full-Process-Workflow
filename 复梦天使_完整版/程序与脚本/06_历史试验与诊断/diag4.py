import bpy
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\星环舞台_lookdev.blend")
scene=bpy.context.scene
scene.render.resolution_percentage=35
meshes=[o for o in scene.objects if o.name.endswith("_mesh")]
# variant 1: no ink shell at all
for o in meshes:
    for m in o.modifiers:
        if m.type=='SOLIDIFY': m.show_render=False
scene.render.filepath=r"E:\MMD\制作\diag_noink.png"
bpy.ops.render.render(write_still=True)
# variant 2: ink shell on, backfacing-opacity (original)
ink=bpy.data.materials["线稿 · 葡萄墨"]
t=ink.node_tree
geo=[n for n in t.nodes if n.bl_idname=='ShaderNodeNewGeometry'][0]
mixn=[n for n in t.nodes if n.bl_idname=='ShaderNodeMixShader'][0]
t.links.new(geo.outputs['Backfacing'],mixn.inputs[0])
for o in meshes:
    for m in o.modifiers:
        if m.type=='SOLIDIFY': m.show_render=True
scene.render.filepath=r"E:\MMD\制作\diag_backink.png"
bpy.ops.render.render(write_still=True)
