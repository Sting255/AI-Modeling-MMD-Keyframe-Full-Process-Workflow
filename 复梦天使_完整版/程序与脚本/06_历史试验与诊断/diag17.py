import bpy, numpy as np
bpy.ops.wm.open_mainfile(filepath=r"E:\MMD\制作\场景.blend")
img=bpy.data.images["发+.png"]
w,h=img.size
px=np.array(img.pixels[:],dtype=np.float32).reshape(h,w,4)
a=px[...,3]
# composite over magenta to visualize alpha
bg=np.array([1,0,1],dtype=np.float32)
comp=px[...,:3]*a[...,None]+bg*(1-a[...,None])
out=bpy.data.images.new("comp",w,h,alpha=False)
rgba=np.concatenate([comp,np.ones((h,w,1),dtype=np.float32)],axis=2)
out.pixels=rgba.ravel().tolist()
out.filepath_raw=r"E:\MMD\制作\diag_fa_comp.png"; out.file_format='PNG'; out.save()
# where alpha>0.5 show only those
mask=(a>0.3).astype(np.float32)[...,None]
out2=bpy.data.images.new("comp2",w,h,alpha=False)
rgba2=np.concatenate([px[...,:3]*mask+bg*(1-mask),np.ones((h,w,1),dtype=np.float32)],axis=2)
out2.pixels=rgba2.ravel().tolist()
out2.filepath_raw=r"E:\MMD\制作\diag_fa_mask.png"; out2.file_format='PNG'; out2.save()
print("rows with alpha", (a>0.3).sum())
