import sys
from pathlib import Path
sys.dont_write_bytecode = True
import bpy
import numpy as np
folder = Path(__file__).parent
sys.path.insert(0,str(folder.parents[3]/'制作工具'))
import dance_physics as physics
scene=bpy.context.scene
meshes = sorted([obj for obj in scene.objects if obj.name.endswith('_mesh')],key=lambda obj:len(obj.data.vertices))
def array(items,attr,size,dtype='f'):
    buf=np.empty(len(items)*size,dtype)
    items.foreach_get(attr,buf)
    return buf.reshape(-1,size)
for obj in meshes:
    for mod in obj.modifiers:
        if mod.type=='SOLIDIFY': mod.show_viewport=False
if __name__=='__main__':
    frames=np.arange(1,scene.frame_end+1,dtype='f')
    for index,obj in enumerate(meshes):
        mesh=obj.data
        arm=obj.find_armature()
        print(index,obj.name,len(mesh.vertices),obj.matrix_world,[(mod.name,mod.type) for mod in obj.modifiers])
        coords=array(mesh.vertices,'co',3)
        tris=array(mesh.loop_triangles,'vertices',3,'i')
        slots=array(mesh.loop_triangles,'material_index',1,'i').ravel()
        materials=[mat.name for mat in mesh.materials]
        groups=[group.name for group in obj.vertex_groups]
        weights=np.array([(vert.index,group.group,group.weight) for vert in mesh.vertices for group in vert.groups if group.weight>.0001])
        bones={bone.name:np.array(bone.head_local) for bone in arm.data.bones}
        for slot in np.unique(slots):
            vids=np.unique(tris[slots==slot]); points=coords[vids]; subset=weights[np.isin(weights[:,0],vids)]
            sums=np.bincount(subset[:,1].astype(int),subset[:,2]); top=sums.argsort()[::-1][:6]
            print(slot, materials[slot],len(vids),np.round(points.min(0),3),np.round(points.max(0),3),[(groups[num],int(sums[num])) for num in top if sums[num]>1])
        for bone in arm.data.bones:
            if bone.name in ['足.L','ひざ.L','足D.L','足2.L','下半身','上半身','腕.L','ひじ.L','手首.L'] or (physics._kind(bone.name)=='skirt' and not bone.name.startswith(tuple(f'スカート_{num:02d}_' for num in range(2,10)))):
                print(bone.name,bone.parent.name,np.round(bone.head_local,3),np.round(bone.tail_local,3))
        motion=physics._Motion(arm,frames)
        pelvis=motion.transform('下半身')[0]
        pos={name:physics._rotate(pelvis.transpose(0,2,1),motion.point(name)-motion.point('下半身')) for name in ['足.L','ひざ.L','足.R','ひざ.R','ひじ.L','ひじ.R','手首.L','手首.R']}
        for side in ('.L','.R'):
            delta=pos['ひざ'+side]-pos['足'+side]
            print('leg',side,delta.min(0),delta.max(0),delta.argmin(0)+1,delta.argmax(0)+1)
        np.savez(folder/f'obj{index}',coords=coords,tris=tris,slots=slots,materials=materials,groups=groups,weights=weights,bones=bones,pos=pos)
