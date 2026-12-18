import numpy as np
from mathutils.bvhtree import BVHTree

import cloth_v3
import cloth_v15
from cloth_v3 import _array, _smooth, _unit


class SelfContact:
    def __init__(self, rest, panel, center, fitted, coat):
        self.panel = panel
        reference = rest[panel.ids]
        height = reference[:, 2]-center[2]
        radius = np.linalg.norm(reference[:, :2]-center[:2], axis=1)
        self.movable = (_smooth((.12-height)/.068)*_smooth((radius-.06)/.07)).astype('f')
        eligible = (height[panel.faces].mean(1) < (.13 if fitted else .09 if coat else .074))
        eligible &= self.movable[panel.faces].max(1) > .04
        self.faces = panel.faces[eligible]
        self.vertices = self.faces.tolist()
        self.seams = panel.group[self.faces]
        triangles = reference[self.faces]
        self.minimum = triangles.min(1)
        self.maximum = triangles.max(1)
        self.anchored = np.zeros(len(panel.mass), 'f')
        np.maximum.at(self.anchored, panel.group, self.movable)
        self.edges = np.unique(np.sort(np.stack([panel.first, panel.second], axis=1), axis=1), axis=0).T
        self.count = np.bincount(self.edges.ravel(), minlength=len(panel.mass)).clip(1).astype('f')
    def contacts(self, points):
        tree = BVHTree.FromPolygons(points.tolist(), self.vertices, all_triangles=True)
        candidates = np.asarray(tree.overlap(tree), dtype=np.intp).reshape(-1, 2)
        pairs = candidates[candidates[:, 0] < candidates[:, 1]]
        left, right = pairs.T
        gap = np.maximum(self.minimum[left]-self.maximum[right], self.minimum[right]-self.maximum[left])
        return pairs[(gap > .005).any(1)]

    def separation(self, points, pairs):
        triangles = points[self.faces[pairs]]
        faces_normal = _unit(np.cross(triangles[:, :, 1]-triangles[:, :, 0],
                                     triangles[:, :, 2]-triangles[:, :, 0]))
        center = triangles.mean(2)
        offset = center[:, 0]-center[:, 1]
        gap = (faces_normal*offset[:, None]).sum(2)
        axis = abs(gap).argmax(1)
        row = np.arange(len(pairs))
        direction = faces_normal[row, axis]*np.where(gap[row, axis] < 0, -1., 1.)[:, None]
        distance = ((triangles-center.mean(1)[:, None, None])*direction[:, None, None]).sum(3)
        depth = distance[:, 1].max(1)-distance[:, 0].min(1)
        amount = np.clip((depth+.0013)*.61, 0, .009)
        groups = self.seams[pairs].ravel()
        pull = direction[:, None, None]*amount[:, None, None, None]
        pull = np.broadcast_to(pull*np.array([1., -1.])[:, None, None], triangles.shape).reshape(-1, 3)
        shift = np.zeros((len(self.panel.mass), 3), 'f')
        np.add.at(shift, groups, pull)
        hits = np.bincount(groups, minlength=len(shift)).clip(1)
        shift /= hits[:, None]
        first, second = self.edges
        for _ in range(2):
            neighbors = np.zeros_like(shift)
            np.add.at(neighbors, first, shift[second])
            np.add.at(neighbors, second, shift[first])
            shift = .78*shift+.22*neighbors/self.count[:, None]
        return (self.anchored[:, None]*shift)[self.panel.group]

    def solve(self, original, points, radial, inner_weight):
        pairs = self.contacts(points)
        initial = len(pairs)
        if not initial:
            return points, (0, 0)
        contact = points-original
        outward = contact/np.maximum(np.linalg.norm(contact, axis=1, keepdims=True), .008)
        base, current = points, points
        for _ in range(2):
            delta = self.separation(current, pairs)
            inward = (delta*outward).sum(1)
            delta -= outward*np.minimum(inward+.0015, 0)[:, None]
            radial_change = (delta*radial).sum(1)
            delta -= radial*(np.minimum(radial_change, 0)[:, None]*inner_weight)
            improved = False
            for scale in (1., .5):
                candidate = current+scale*delta
                offset = candidate-base
                offset *= np.minimum(1., .013/np.maximum(np.linalg.norm(offset, axis=1), 1e-8))[:, None]
                candidate = base+offset
                next_pairs = self.contacts(candidate)
                if len(next_pairs) < len(pairs):
                    current, pairs = candidate, next_pairs
                    improved = True
                    break
            if not improved or not len(pairs):
                break
        return current, (initial, len(pairs))


class Corrector(cloth_v15.Corrector):
    def __init__(self, obj):
        super().__init__(obj)
        rest = _array(obj.data.vertices, 'co', 3)
        self.self_contact = SelfContact(rest, self.hem, self.center, self.fitted, self.coat)
        self.contact_counts = (0, 0)

    def skirt(self, original, projected, outward):
        draped = super().skirt(original, projected, outward)
        inner_weight = _smooth(self.edge*1.5)
        result, self.contact_counts = self.self_contact.solve(original, draped, outward, inner_weight)
        return result


def install(concert):
    cloth_v3.install(concert)
    for performer in concert.cast:
        performer._cloth_v3 = Corrector(performer.obj)
