import bpy
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\场景.blend")
for img in bpy.data.images:
    if img.name.startswith("发+"):
        print("IMG",img.name,img.filepath,tuple(img.size),img.depth,img.alpha_mode)
import numpy as np
img=bpy.data.images["发+.png"]
px=np.array(img.pixels[:],dtype=np.float32).reshape(img.size[1],img.size[0],4)
a=px[...,3]
print("ALPHA stats min",a.min(),"max",a.max(),"mean",round(float(a.mean()),4))
print("hist",np.histogram(a,bins=[0,0.01,0.25,0.5,0.75,0.99,1.01])[0])
rgb=px[...,:3]
print("RGB mean where a>0.5",rgb[a>0.5].mean(axis=0) if (a>0.5).any() else None)
print("RGB mean where a<0.01",rgb[a<0.01].mean(axis=0) if (a<0.01).any() else None)
img.filepath_raw=r"E:\MMD\制作\diag_fa.png"; img.file_format='PNG'; img.save()
img2=bpy.data.images.load(r"E:\MMD\制作\diag_fa.png")
