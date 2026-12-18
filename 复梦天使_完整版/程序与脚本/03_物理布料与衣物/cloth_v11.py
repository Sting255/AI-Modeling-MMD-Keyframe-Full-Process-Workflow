"""Render-only corrections in mesh space for concert versions 11 through 14."""

import numpy as np
from mathutils.bvhtree import BVHTree

import cloth_v3
from cloth_v3 import _array, _smooth, _unit


def groups(index, rest, tris, slots):
    lateral = rest[tris, 0].mean(1)
    sleeve = np.isin(slots, ([4, 58], [38, 40, 44], [52])[index])
    hand = slots == (8, 6, 6)[index]
    for sign in (1, -1):
        yield (tris[sleeve & (sign*lateral > (.285, .21, .23)[index])],
               tris[hand & (sign*lateral > (.516, .399, .466)[index])])


def edges(faces):
    pairs = faces[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2)
    return np.unique(np.sort(pairs, axis=1), axis=0).T


class Panel:
    def __init__(self, rest, faces):
        self.ids, local = np.unique(faces.ravel(), return_inverse=True)
        self.faces = local.reshape(-1, 3)
        self.corners = np.ascontiguousarray(self.faces.T, dtype=np.intp)
        self.start, self.end = edges(self.faces)
        self.length = np.linalg.norm(rest[self.ids[self.start]] - rest[self.ids[self.end]], axis=1)
        self.degree = np.bincount(np.concatenate([self.start, self.end]))[:, None].astype('f')

    def relax(self, points):
        delta = points[self.end] - points[self.start]
        length = np.linalg.norm(delta, axis=1)
        stretched = length > self.length * 1.08
        if not stretched.any():
            return
        amount = np.minimum(length[stretched] - self.length[stretched] * 1.08, .004)
        pull = delta[stretched] * (amount / length[stretched])[:, None]
        changes = np.zeros_like(points)
        np.add.at(changes, self.start[stretched], pull)
        np.add.at(changes, self.end[stretched], -pull)
        points += changes / self.degree

    def write(self, points, coords, normals):
        coords[self.ids] = points
        if normals is None:
            return
        triangles = points[self.faces]
        area = np.cross(triangles[:, 1]-triangles[:, 0], triangles[:, 2]-triangles[:, 0])
        sums = np.stack([sum(np.bincount(corner, component, len(points)) for corner in self.corners)
                         for component in area.T], axis=1).astype('f')
        valid = (sums*sums).sum(1) > 1.e-16
        normals[self.ids[valid]] = _unit(sums[valid])


class Cuff(Panel):
    def __init__(self, rest, cloth, skin):
        super().__init__(rest, cloth)
        tree = BVHTree.FromPolygons(rest.tolist(), skin.tolist(), all_triangles=True)
        lateral = np.abs(rest[self.ids, 0])
        self.active = np.flatnonzero(lateral > .47)
        self.weight = _smooth((lateral[self.active] - .47) / .02)
        self.contact = skin[[tree.find_nearest(point)[2] for point in rest[self.ids[self.active]]]]
        self.clearance = .004 if rest[self.ids[0], 0] > 0 else .001

    def apply(self, coords, normals):
        points = coords[self.ids]
        self.relax(points)
        skin = coords[self.contact]
        normal = _unit(np.cross(skin[:, 1]-skin[:, 0], skin[:, 2]-skin[:, 0]))
        gap = ((points[self.active]-skin[:, 0])*normal).sum(1)
        offset = self.weight * np.clip(self.clearance-gap, 0, .006)
        points[self.active] += normal * offset[:, None]
        self.relax(points)
        self.relax(points)
        self.write(points, coords, normals)


class Corrector(cloth_v3.Corrector):
    def __init__(self, obj):
        super().__init__(obj, {'dance_version': 10})
        mesh = obj.data
        rest = _array(mesh.vertices, 'co', 3)
        self.hem = Panel(rest, self.faces)
        self.cuffs = []
        if len(mesh.materials) > 58 and mesh.materials[58].name.split('.')[0] == '袖':
            tris = _array(mesh.loop_triangles, 'vertices', 3, 'i')
            slots = _array(mesh.loop_triangles, 'material_index', 1, 'i').ravel()
            lateral = rest[tris, 0].mean(1)
            for sign, (cloth, _) in zip((1, -1), groups(0, rest, tris, slots)):
                skin = tris[(slots == 8) & (sign*lateral > .44)]
                self.cuffs.append(Cuff(rest, cloth, skin))

    def apply(self, coords, graph, normals=None):
        super().apply(coords, graph)
        points = coords[self.hem.ids]
        self.hem.relax(points)
        self.hem.write(points, coords, normals)
        for cuff in self.cuffs:
            cuff.apply(coords, normals)


def install(concert):
    if concert.scene.get('dance_version') not in (11, 12, 13, 14):
        raise ValueError('Expected concert version 11 through 14')
    cloth_v3.install(concert)
    for performer in concert.cast:
        performer._cloth_v3 = Corrector(performer.obj)
