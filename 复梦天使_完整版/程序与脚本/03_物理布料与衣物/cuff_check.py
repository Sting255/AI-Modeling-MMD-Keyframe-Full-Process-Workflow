import sys
import json
import time
from pathlib import Path
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree


tools = Path(__file__).resolve().parent
sys.path.insert(0,str(tools))
from cloth_v3 import _array, Corrector
import cloth_v11


scene = bpy.context.scene
folder = tools.parent/'制作'/'动作'/{8:'第八版',9:'第九版',10:'第十版',11:'第十一版',12:'第十二版',13:'第十三版',
                                  14:'第十四版',15:'第十五版',16:'第十六版',17:'第十七版'}[scene['dance_version']]
meshes = sorted([obj for obj in scene.objects if obj.name.endswith('_mesh')],key=lambda obj:len(obj.data.vertices))
windows = [(0,4556,4584),(0,5134,5164),(1,1911,1947),(1,1982,2019),(2,9762,9787)]


class Cuff:
    def __init__(self,index):
        self.obj = meshes[index]
        for modifier in self.obj.modifiers:
            if modifier.type=='SOLIDIFY':
                modifier.show_viewport = False
        mesh = self.obj.data
        tris = _array(mesh.loop_triangles,'vertices',3,'i')
        slots = _array(mesh.loop_triangles,'material_index',1,'i').ravel()
        rest = _array(mesh.vertices,'co',3)
        if scene['dance_version'] == 17:
            from cloth_v17 import Corrector as Garment
            self.corrector = Garment(self.obj)
        elif scene['dance_version'] == 16:
            from cloth_v16 import Corrector as Garment
            self.corrector = Garment(self.obj)
        elif scene['dance_version'] == 15:
            from cloth_v15 import Corrector as Garment
            self.corrector = Garment(self.obj)
        else:
            self.corrector = cloth_v11.Corrector(self.obj) if scene['dance_version'] in (11,12,13,14) else None
        self.groups = []
        for cloth,fingers in cloth_v11.groups(index,rest,tris,slots):
            self.groups.extend([cloth.tolist(),fingers.tolist()])

    def count(self,frame):
        scene.frame_set(frame)
        graph = bpy.context.evaluated_depsgraph_get()
        coords = _array(self.obj.evaluated_get(graph).data.vertices,'co',3)
        if self.corrector:
            self.corrector.apply(coords,graph)
        return self.overlaps(coords)

    def overlaps(self,coords):
        coords = coords.tolist()
        left,palm,right,other = [BVHTree.FromPolygons(coords,group,all_triangles=True) for group in self.groups]
        return [len(first.overlap(second)) for first,second in [(left,palm),(right,other),(left,other),(right,palm)]]


def compare(cuffs):
    for index,cuff in enumerate(cuffs):
        old = Corrector(cuff.obj,{'dance_version':10})
        new = cuff.corrector or cloth_v11.Corrector(cuff.obj)
        panels = [new.hem,*new.cuffs]
        tris = _array(cuff.obj.data.loop_triangles,'vertices',3,'i')
        body = tris[np.isin(tris,new.body).all(1)].tolist()
        hem = new.faces.tolist()
        stats = {10:[],11:[]}
        samples = [frame for actor,start,end in windows if actor==index
                   for frame in (start,(start+end)//2,end)]
        if index==0:
            samples.extend([4561,5151])
        samples.extend([400,3200,7200])
        for frame in samples:
            scene.frame_set(frame)
            graph = bpy.context.evaluated_depsgraph_get()
            mesh = cuff.obj.evaluated_get(graph).data
            raw = _array(mesh.vertices,'co',3)
            base = _array(mesh.vertices,'normal',3)
            skin = BVHTree.FromPolygons(raw.tolist(),body,all_triangles=True)
            for version,solver in [(10,old),(11,new)]:
                coords,normals = raw.copy(),base.copy()
                started = time.perf_counter()
                solver.apply(coords,graph,normals)
                elapsed = (time.perf_counter()-started)*1000
                assert np.isfinite(coords).all() and np.isfinite(normals).all()
                strain = []
                for panel in panels:
                    points = coords[panel.ids]
                    lengths = np.linalg.norm(points[panel.start]-points[panel.end],axis=1)
                    strain.append(round(float(np.maximum(lengths-1.08*panel.length,0).sum()*1000),2))
                hits = cuff.overlaps(coords)
                skirt = BVHTree.FromPolygons(coords.tolist(),hem,all_triangles=True)
                intersections = len(skirt.overlap(skin))
                stats[version].append([*hits,intersections,*strain,elapsed])
                print(index,frame,version,hits,intersections,strain,round(elapsed,2),flush=True)
        for version,rows in stats.items():
            totals = np.sum(rows,axis=0)
            print('Summary',index,version,len(rows),'hits L/R/cross/cross/hem',totals[:5],
                  'excess mm hem/L/R',totals[5:-1],'median ms',round(float(np.median(np.array(rows)[:,-1])),2))


def report_windows(cuffs):
    report = {}
    for index,start,end in windows:
        results = {frame:cuffs[index].count(frame) for frame in range(start,end+1)}
        report.update(results)
        print(index,start,np.max(list(results.values()),axis=0),[(frame,value) for frame,value in results.items() if sum(value)>100],flush=True)
    folder.mkdir(parents=True,exist_ok=True)
    (folder/'袖口.json').write_text(json.dumps(report),encoding='utf8')


if __name__=='__main__':
    cuffs = [Cuff(index) for index in range(3)]
    if '--compare' in sys.argv:
        compare(cuffs)
    else:
        report_windows(cuffs)
