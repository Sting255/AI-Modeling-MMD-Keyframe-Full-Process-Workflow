import bpy
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\星环舞台_lookdev.blend")
scene=bpy.context.scene
scene.render.resolution_percentage=30
meshes=[o for o in scene.objects if o.name.endswith("_mesh")]
ink=bpy.data.materials["线稿 · 葡萄墨"]
geo=[n for n in ink.node_tree.nodes if n.bl_idname=='ShaderNodeNewGeometry'][0]
mixn=[n for n in ink.node_tree.nodes if n.bl_idname=='ShaderNodeMixShader'][0]
def run(tag, offset, thick, socket):
    for o in meshes:
        m=o.modifiers["外轮廓 · 墨线"]
        m.offset=offset; m.thickness=thick
    for l in list(ink.node_tree.links):
        if l.to_node==mixn and l.to_socket==mixn.inputs[0]:
            ink.node_tree.links.remove(l)
    ink.node_tree.links.new(geo.outputs[socket],mixn.inputs[0])
    scene.render.filepath=fr"E:\MMD\制作\diag_{tag}.png"
    bpy.ops.render.render(write_still=True)
run("A_out_back", 1, .0045, 'Backfacing')
run("B_in_back", -1, .0045, 'Backfacing')
run("C_out_front", 1, .0045, 'Frontfacing')
run("D_in_front", -1, .0045, 'Frontfacing')
