import bpy
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\星环舞台_lookdev.blend")
scene=bpy.context.scene
scene.render.resolution_percentage=40
meshes=[o for o in scene.objects if o.name.endswith("_mesh")]
ink=bpy.data.materials["线稿 · 葡萄墨"]
t=ink.node_tree
mixn=[n for n in t.nodes if n.bl_idname=='ShaderNodeMixShader'][0]
inv=[n for n in t.nodes if n.bl_idname=='ShaderNodeMath' and n.operation=='SUBTRACT'][0]
t.links.new(inv.outputs[0],mixn.inputs[0])
for o in meshes:
    m=o.modifiers["外轮廓 · 墨线"]; m.offset=1; m.thickness=.0045
scene.render.filepath=r"E:\MMD\制作\diag_fix.png"
bpy.ops.render.render(write_still=True)
