import bpy, numpy as np
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\星环舞台_lookdev.blend")
o=[x for x in bpy.data.objects if x.name.endswith("_mesh")][0]
for m in o.data.materials:
    if m and m.name.split(".")[0]=="发+":
        t=m.node_tree
        for l in t.links:
            print("LINK",l.from_node.name,".",l.from_socket.name,"->",l.to_node.name,".",l.to_socket.name)
        tex=t.nodes.get("mmd_base_tex")
        print("TEX image",tex.image.name,"alpha_mode",tex.image.alpha_mode,"interp",tex.interpolation,"ext",tex.extension)
        img=tex.image
        px=np.array(img.pixels[:],dtype=np.float32).reshape(img.size[1],img.size[0],4)
        a=px[...,3]
        print("alpha<0.01 frac",float((a<0.01).mean()),"a in (0,0.5)",float(((a>=0.01)&(a<0.5)).mean()),"a>=0.5",float((a>=0.5).mean()))
        for lo,hi in [(0,0.01),(0.01,0.5),(0.5,0.9),(0.9,1.01)]:
            sel=(a>=lo)&(a<hi)
            if sel.any(): print("  a[%.2f,%.2f) n=%d rgb=%s"%(lo,hi,sel.sum(),np.round(px[...,:3][sel].mean(axis=0),3)))
