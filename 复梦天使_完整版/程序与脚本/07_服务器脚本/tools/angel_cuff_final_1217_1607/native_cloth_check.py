"""Run in background Blender on physics.blend with -- <label> [frame ...].

Use -- <label> --merge <part1> <part2> to consolidate disjoint frame batches.
All distances use object coordinates. The lower skin subset uses rest triangle
centroids below the thigh root plus .045. It is included in the leg total.
"""

import csv
import json
from pathlib import Path
import sys

import bpy
import numpy as np

tools = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(tools))
import cloth_v11
from cloth_v17 import Surface
from native_cloth import Corrector, _array, peak_excess


class Snapshot(Corrector):
    def finish_hem(self, coords, normals):
        self.before = coords.copy()
        super().finish_hem(coords, normals)


class Probe:
    def __init__(self, obj):
        self.obj = obj
        for modifier in obj.modifiers:
            if modifier.type == 'SOLIDIFY':
                modifier.show_viewport = False
        solver = self.solver = Snapshot(obj)
        self.previous = None
        mesh = obj.data
        rest = _array(mesh.vertices, 'co', 3)
        tris = _array(mesh.loop_triangles, 'vertices', 3, 'i')
        slots = _array(mesh.loop_triangles, 'material_index', 1, 'i').ravel()
        index = 0 if solver.fitted else 1 if solver.coat else 2
        self.hem = Surface(solver.faces)
        skin = solver.obstacles[1]
        faces = skin.ids[np.asarray(skin.faces)]
        self.lower = Surface(faces[rest[faces, 2].mean(1) < solver.center[2]+.045])
        self.sleeves = []
        self.hands = []
        self.arms = []
        lateral = rest[tris, 0].mean(1)
        for sign, (cloth, hand) in zip((1, -1), cloth_v11.groups(index, rest, tris, slots)):
            self.sleeves.append(Surface(cloth))
            self.hands.append(Surface(hand))
            self.arms.append(Surface(tris[(slots == (8, 6, 6)[index]) &
                                          (sign*lateral > (.29, .21, .23)[index]) &
                                          (sign*lateral <= (.516, .399, .466)[index])]))
        print(obj.name, index, [(slot, mesh.materials[slot].name) for slot in
                               ([8, 10, 54], [6, 4, 48, 42], [6, 10, 62, 54])[index]], flush=True)

    def measure(self, coords):
        solver = self.solver
        hem = self.hem.tree(coords)
        inner, leg = [len(hem.overlap(body.tree(coords))) for body in solver.obstacles]
        points = coords[solver.hem.ids]
        lower = len(hem.overlap(self.lower.tree(coords))) if leg else 0
        result = dict(leg=leg, lower=lower, inner=inner, self_pairs=len(solver.self_contact.contacts(points)))
        hands = [hand.tree(coords) for hand in self.hands]
        result['palms'] = len(hands[0].overlap(hands[1]))
        sleeves = []
        for index, side in enumerate(('L', 'R')):
            cloth = self.sleeves[index].tree(coords)
            sleeves.append(cloth)
            result[side+'_hand'] = len(cloth.overlap(hands[index]))
            result[side+'_arm'] = len(cloth.overlap(self.arms[index].tree(coords)))
            result[side+'_cross'] = len(cloth.overlap(hands[1-index]))
        result['sleeves'] = len(sleeves[0].overlap(sleeves[1]))
        for name, panel in zip(('hem', 'left', 'right'), (solver.hem, *solver.cuffs)):
            result[name+'_peak_excess'] = float(peak_excess(panel, coords[panel.ids]))
        return result

    def sample(self, graph):
        mesh = self.obj.evaluated_get(graph).data
        assert len(mesh.vertices) == len(self.obj.data.vertices)
        coords = _array(mesh.vertices, 'co', 3)
        normals = _array(mesh.vertices, 'normal', 3)
        self.solver.apply(coords, graph, normals)
        assert np.isfinite(coords).all() and np.isfinite(normals).all()
        before = self.measure(self.solver.before)
        delta = coords-self.solver.before
        frame = graph.scene_eval.frame_current
        change = None
        if self.previous and self.previous[0] == frame-1:
            change = float(np.linalg.norm(delta-self.previous[1], axis=1).max())
        self.previous = frame, delta
        return {**{'before_'+key: value for key, value in before.items()}, **self.measure(coords),
                'max_shift': float(np.linalg.norm(delta, axis=1).max()), 'change': change}


def summarize(rows):
    metrics = {}
    groups = dict(leg=('leg',), lower=('lower',), inner=('inner',),
                              self_pairs=('self_pairs',), hand=('L_hand', 'R_hand'),
                              arm=('L_arm', 'R_arm'), cross=('L_cross', 'R_cross'))
    for name in ('palms', 'sleeves'):
        if all(name in row for row in rows):
            groups[name] = (name,)
    for name, columns in groups.items():
        before = np.array([[int(row['before_'+key]) for key in columns] for row in rows])
        after = np.array([[int(row[key]) for key in columns] for row in rows])
        metrics[name] = dict(before=int(before.sum()), after=int(after.sum()),
                             affected_before=int(before.any(1).sum()), affected_after=int(after.any(1).sum()),
                             increased=int((after > before).any(1).sum()))
    changes = [float(row['change']) for row in rows if row['change'] not in (None, '')]
    peaks = [float(row[key])-float(row['before_'+key]) for row in rows
             for key in ('hem_peak_excess', 'left_peak_excess', 'right_peak_excess')]
    return dict(frames=len({row['frame'] for row in rows}), actor_frames=len(rows), pairs=metrics,
                max_shift=max(float(row['max_shift']) for row in rows),
                max_change=max(changes, default=None), consecutive_samples=len(changes),
                max_added_peak_excess=max(peaks))


def report(folder, label, rows):
    actors = sorted({row['actor'] for row in rows})
    summary = dict(total=summarize(rows), actors={
        actor: summarize([row for row in rows if row['actor'] == actor]) for actor in actors})
    (folder/(label+'.json')).write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')


def main():
    args = sys.argv[sys.argv.index('--')+1:]
    label = args[0]
    if not label.replace('_', '').isalnum():
        raise ValueError(label)
    folder = tools.parent/'制作'/'原生60帧'/'全曲'/'布料检查'
    folder.mkdir(exist_ok=True)
    rows = []
    if args[1:2] == ['--merge']:
        for part in args[2:]:
            if not part.replace('_', '').isalnum() or part == label:
                raise ValueError(part)
            with (folder/(part+'.csv')).open(encoding='utf-8-sig', newline='') as source:
                rows.extend(csv.DictReader(source))
        rows.sort(key=lambda row: (int(row['frame']), row['actor']))
        assert len({(row['frame'], row['actor']) for row in rows}) == len(rows)
        assert len(rows) == 3*len({row['frame'] for row in rows})
        with (folder/(label+'.csv')).open('w', encoding='utf-8-sig', newline='') as output:
            writer = csv.DictWriter(output, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
        report(folder, label, rows)
        return
    scene = bpy.context.scene
    frames = sorted(set(map(int, args[1:]))) if len(args) > 1 else sorted(set(
        range(scene.frame_start, scene.frame_end+1, 120)) |
        set(range(1, 13)) | set(range(3836, 3854)) | set(range(9766, 9797)) |
        set(range(299, 314)) | set(range(10512, 10523)) |
        set(range(593, 616)) | set(range(5140, 5167)) | set(range(9226, 9257)) |
        set(range(10550, 10573)) | set(range(11309, 11316)) |
        {1, 2, 180, 1929, 2000, 2074, 2773, 2836, 4561, 4758, 5151, 6991, 7606,
         8046, 9530, 9775, 11040, 11312, 11444, 11446})
    cast = [Probe(obj) for obj in scene.objects if obj.name.endswith('_mesh') and obj.type == 'MESH']
    assert len(cast) == 3
    writer = None
    with (folder/(label+'.csv')).open('w', encoding='utf-8-sig', newline='') as output:
        for frame in frames:
            assert scene.frame_start <= frame <= scene.frame_end
            if frame > scene.get('native_physics_start', scene.frame_start):
                scene.frame_set(frame-1)
                graph = bpy.context.evaluated_depsgraph_get()
                for probe in cast:
                    probe.solver.prime(probe.obj.evaluated_get(graph).data, graph)
            scene.frame_set(frame)
            graph = bpy.context.evaluated_depsgraph_get()
            for probe in cast:
                row = dict(frame=frame, actor=probe.obj.name, **probe.sample(graph))
                if writer is None:
                    writer = csv.DictWriter(output, fieldnames=row)
                    writer.writeheader()
                writer.writerow(row)
                rows.append(row)
            output.flush()
            print('checked', frame, flush=True)
    report(folder, label, rows)


if __name__ == '__main__':
    main()
