from pathlib import Path
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).parent))
from read import *
from mathutils.bvhtree import BVHTree
import cloth_v3
if scene.get('dance_version') == 17:
    import cloth_v17 as mesh_cloth
elif scene.get('dance_version') == 16:
    import cloth_v16 as mesh_cloth
elif scene.get('dance_version') == 15:
    import cloth_v15 as mesh_cloth
elif scene.get('dance_version') in (11,12,13,14):
    import cloth_v11 as mesh_cloth
else:
    mesh_cloth = cloth_v3
import json
import time

args=sys.argv[sys.argv.index('--')+1:]
tag=args[0]
arms=[obj.find_armature() for obj in meshes]
samples=[1,939,1171,1211,1251,1399,1971,1999,2237,2329,2569,2773,3169,4475,4571,5013,6027,6531,6913,6991,7307,7535,7618,7761,7785,7797,7967,8049,8721,9107,9527,9707,9751,9753,10497,10897,11201]
if 'wide' in args: samples=sorted(set(samples+list(range(12,11447,48))+list(range(9700,9780,3))+list(range(7740,7820,3))))
if 'depth' in args: samples=[7596,7618,9527,11196,11201,11244,11436]
if 'bake' in args:
    report=cloth_v3.bake(scene,arms)
    (folder/(tag+'physics.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
elif 'bones' in args:
    frames=np.arange(1,scene.frame_end+1,dtype='f')
    for arm in arms:
        curves=physics._channels(arm)
        names=[pose.name for pose in arm.pose.bones if physics._kind(pose.name)=='skirt' and pose.path_from_id('rotation_quaternion') in curves]
        values=np.stack([physics._sample(curves[arm.pose.bones[name].path_from_id('rotation_quaternion')],[1,0,0,0],frames) for name in names],1).astype('f')
        cloth_v3._skirt(arm,frames,names,values)
        physics._write(arm,frames,names,values)
if 'mesh' in args:
    correctors=[mesh_cloth.Corrector(obj) for obj in meshes]
if 'render' in args:
    import concert
    if 'mesh' in args:
        mesh_cloth.install(concert)
    for frame in (9751,7785,1971,6913,1211,9707,7761,3169,9107):
        image=concert.Image.frombytes('RGBA',concert.size,concert.render(frame),'raw','RGBA',0,-1)
        image.convert('RGB').save(folder/f'{tag}{frame}.png')
categories=[]
for index,obj in enumerate(meshes):
    mesh=obj.data
    coords=array(mesh.vertices,'co',3)
    tris=array(mesh.loop_triangles,'vertices',3,'i')
    slots=array(mesh.loop_triangles,'material_index',1,'i').ravel()
    skirt=np.isin(slots,([50,52],[38,40,44],[2])[index]) & (coords[tris,2].mean(1)<(1.15,.88,.99)[index]) & (np.abs(coords[tris,0].mean(1))<(.22,.22,.3)[index])
    leg=np.isin(slots,([10],[4,48],[10,62])[index]) & (coords[tris,2].mean(1)<(.96,.72,.86)[index])
    inner=slots==(54,42,54)[index]
    sleeve=np.isin(slots,([4,58],[38,40,44],[52])[index]) & (np.abs(coords[tris,0].mean(1))>(.285,.21,.23)[index])
    hand=np.isin(slots,([8],[6],[6])[index]) & (np.abs(coords[tris,0].mean(1))>(.29,.21,.23)[index])
    edge=np.concatenate([tris[skirt][:,[0,1]],tris[skirt][:,[1,2]],tris[skirt][:,[0,2]]])
    lengths=np.linalg.norm(coords[edge[:,0]]-coords[edge[:,1]],axis=1)
    categories.append(([tris[mask].tolist() for mask in [skirt,leg,inner,sleeve,hand]],edge,lengths,coords))
def measure(co,index):
    groups,edge,lengths,rest=categories[index]
    points=co.tolist()
    skirt,leg,inner,sleeve,hand=[BVHTree.FromPolygons(points,group,all_triangles=True) for group in groups]
    extent=np.linalg.norm(co[edge[:,0]]-co[edge[:,1]],axis=1)
    contacts=sleeve.overlap(hand)
    touched=np.unique([groups[4][pair[1]] for pair in contacts]).astype(int)
    distal=sum(abs(rest[groups[4][pair[1]],0]).mean()>(.516,.399,.466)[index] for pair in contacts)
    return [len(skirt.overlap(leg)),len(skirt.overlap(inner)),len(contacts),round(float(np.max(extent/(lengths+.003))),2),round(float(np.max(extent-lengths))*1000,1),len(touched),int(distal)]

def depth_summary(coords,corrector):
    detector=corrector.self_contact
    points=coords[corrector.hem.ids]
    pairs=detector.contacts(points)
    if not len(pairs):
        return {'pairs':0,'axis_shift_mm':None,'above_2_mm':0}
    triangles=points[detector.faces[pairs]]
    triangles-=triangles.mean(axis=(1,2),keepdims=True)
    edges=np.roll(triangles,-1,axis=2)-triangles
    normals=np.cross(edges[:,:,0],edges[:,:,1])
    edges_cross=np.cross(edges[:,0,:,None],edges[:,1,None,:]).reshape(-1,9,3)
    axes=cloth_v3._unit(np.concatenate([normals,edges_cross],axis=1))
    spans=np.einsum('pfvc,pac->pfva',triangles,axes)
    forward=spans[:,1].max(1)-spans[:,0].min(1)
    reverse=spans[:,0].max(1)-spans[:,1].min(1)
    shift=np.where(np.linalg.norm(axes,axis=2)>.9,np.minimum(forward,reverse),np.inf).min(1)*1000
    return {'pairs':len(pairs),'axis_shift_mm':np.percentile(shift,[50,90,100]).round(3).tolist(),
            'above_2_mm':int((shift>2).sum())}

results={'rest':[measure(group[3],idx) for idx,group in enumerate(categories)]}
contacts={}
depths={}
print('rest',results['rest'],flush=True)
times=[]
for frame in samples:
    scene.frame_set(frame)
    graph=bpy.context.evaluated_depsgraph_get()
    results[frame]=[]
    if scene.get('dance_version') in (16,17) and 'mesh' in args:
        contacts[frame]=[]
        if 'depth' in args:
            depths[frame]=[]
    for index,obj in enumerate(meshes):
        data=obj.evaluated_get(graph).data
        coords=array(data.vertices,'co',3)
        if 'mesh' in args:
            start=time.perf_counter()
            correctors[index].apply(coords,graph)
            times.append(time.perf_counter()-start)
        results[frame].append(measure(coords,index))
        if frame in contacts:
            contacts[frame].append(correctors[index].contact_counts)
        if frame in depths:
            depths[frame].append(depth_summary(coords,correctors[index]))
    print(frame,results[frame],flush=True)
if times:print('ms',sum(times)*1000/len(samples))
(folder/(tag+'.json')).write_text(json.dumps(results),encoding='utf8')
if contacts:
    (folder/(tag+'_自碰撞.json')).write_text(json.dumps(contacts),encoding='utf8')
if depths:
    report={'method':'在未缩放的模型空间，以三角面法线与边叉积轴做局部分离量估算，依次记录第50、第90和最大值。',
            'frames':depths}
    (folder/(tag+'_分离尺度.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
