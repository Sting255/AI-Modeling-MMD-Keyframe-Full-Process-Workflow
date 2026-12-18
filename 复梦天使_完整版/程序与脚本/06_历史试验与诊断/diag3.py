import bpy
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\场景.blend")
for o in bpy.data.objects:
    if not o.name.endswith("_mesh"): continue
    for mat in o.data.materials:
        if mat and mat.name.split(".")[0]=="目影":
            print("OBJ",o.name,"MAT",mat.name)
            for n in mat.node_tree.nodes:
                print("  node",n.bl_idname,n.name)
            for l in mat.node_tree.links:
                print("  link",l.from_node.name,"->",l.to_node.name)
            g=mat.node_tree.nodes.get("mmd_shader")
            if g and g.node_tree:
                print("  GROUP",g.node_tree.name)
                for n in g.node_tree.nodes: print("    g",n.bl_idname,n.name)
