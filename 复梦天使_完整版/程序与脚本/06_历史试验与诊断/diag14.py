import bpy
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\场景.blend")
o=[x for x in bpy.data.objects if x.name.endswith("_mesh")][0]
m=[x for x in o.data.materials if x.name=="发+"][0]
for n in m.node_tree.nodes:
    print("NODE",n.bl_idname,n.name)
    if n.bl_idname=="ShaderNodeTexImage":
        print("   img",n.image.name if n.image else None,"vector linked",n.inputs[0].is_linked)
        if n.inputs[0].is_linked:
            src=n.inputs[0].links[0].from_node
            print("   src",src.bl_idname,src.name)
            if src.bl_idname=="ShaderNodeGroup":
                for gg in src.node_tree.nodes: print("      g",gg.bl_idname,gg.name)
for l in m.node_tree.links:
    print("LINK",l.from_node.name,".",l.from_socket.name,"->",l.to_node.name,".",l.to_socket.name)
g=m.node_tree.nodes.get("mmd_shader")
print("GROUP inputs:",[ (i.name,i.in_out,i.socket_type) for i in g.node_tree.interface.items_tree])
