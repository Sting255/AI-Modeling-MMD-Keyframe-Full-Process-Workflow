import bpy, numpy as np
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\星环舞台_lookdev.blend")
o=[x for x in bpy.data.objects if x.name.endswith("_mesh")][0]
for m in o.data.materials:
    if m.name.split(".")[0] not in ("发","发+"): continue
    t=m.node_tree.nodes.get("mmd_base_tex")
    print("MAT",m.name)
    print("  img",t.image.name,"amode",t.image.alpha_mode,"colorspace",t.image.colorspace_settings.name)
    print("  links",[l.from_node.name+"."+l.from_socket.name+"->"+l.to_node.name+"."+l.to_socket.name for l in m.node_tree.links])
    tex=o.data.materials[m.name].node_tree.nodes.get("mmd_base_tex")
    # what UV does the texture actually receive?
    uv=t.inputs[0].links[0].from_node
    print("  uv src",uv.bl_idname,uv.name)
    for n in uv.node_tree.nodes:
        if n.bl_idname=="ShaderNodeUVMap": print("   uvm",n.uv_map)
    if n.bl_idname=="ShaderNodeTexCoord": print("   uses texture coordinate default UV")
