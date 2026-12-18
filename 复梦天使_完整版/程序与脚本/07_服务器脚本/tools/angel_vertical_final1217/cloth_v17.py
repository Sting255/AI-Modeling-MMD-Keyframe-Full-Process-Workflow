import numpy as np
from mathutils.bvhtree import BVHTree

import cloth_v3
import cloth_v11
import cloth_v16
from cloth_v3 import _array, _smooth, _unit


class Surface:
    def __init__(self, faces):
        self.ids, faces = np.unique(faces, return_inverse=True)
        self.faces = faces.reshape(-1, 3).tolist()

    def tree(self, coords):
        return BVHTree.FromPolygons(coords[self.ids].tolist(), self.faces, all_triangles=True)


class CuffContact:
    def __init__(self, rest, panel, skin, distal, sign):
        self.panel = panel
        self.skin = Surface(skin)
        self.distal = Surface(distal)
        self.active = _smooth((sign*rest[panel.ids, 0]-.43)/.07)
        self.reference = rest[panel.ids]
        self.faces = panel.faces.tolist()

    def tree(self, points):
        return BVHTree.FromPolygons(points.tolist(), self.faces, all_triangles=True)

    def ease_fold(self, coords, forearm, frame, normals):
        envelope = float(_smooth(min(frame-5144., 5155.-frame)/2))
        if envelope <= 0:
            return
        original = coords[self.panel.ids]
        center = np.array([-.50044, .03377, 1.07255], dtype='f')
        influence = self.active*_smooth((.050-np.linalg.norm(self.reference-center, axis=1))/.034)
        candidate = original-.005*envelope*influence[:, None]*forearm
        skin = self.skin.tree(coords)
        distal = self.distal.tree(coords)
        before, after = self.tree(original), self.tree(candidate)
        if (len(after.overlap(distal)) <= len(before.overlap(distal))
                and len(after.overlap(skin)) <= len(before.overlap(skin))):
            self.panel.write(candidate, coords, normals)

    def apply(self, coords, axes, normals):
        original = coords[self.panel.ids]
        distal = self.distal.tree(coords)
        surface = self.tree(original)
        pairs = surface.overlap(distal)
        if not pairs:
            return
        skin = self.skin.tree(coords)
        limit = len(surface.overlap(skin))
        best, count = original, len(pairs)
        touched = self.panel.faces[np.unique(np.asarray(pairs)[:, 0])]
        center = self.reference[np.unique(touched)].mean(0)
        falloff = _smooth((.073-np.linalg.norm(self.reference-center, axis=1))/.045)
        triangles = coords[self.distal.ids][np.asarray(self.distal.faces)[np.unique(np.asarray(pairs)[:, 1])]]
        normal = _unit(np.cross(triangles[:, 1]-triangles[:, 0],
                                triangles[:, 2]-triangles[:, 0]).mean(0, keepdims=True))[0]
        forearm, hand = axes
        directions = (-forearm, normal, -hand, _unit((normal-forearm)[None])[0])
        for amount in (.003, .006, .010, .014, .018):
            for direction in directions:
                for influence in (self.active*falloff, self.active):
                    candidate = original+amount*influence[:, None]*direction
                    tree = self.tree(candidate)
                    remaining = len(tree.overlap(distal))
                    if remaining < count and len(tree.overlap(skin)) <= limit:
                        best, count = candidate, remaining
                    if not count:
                        self.panel.write(best, coords, normals)
                        return
        tangent = _unit(np.cross(forearm, normal)[None])[0]
        lift = np.cross(tangent, forearm)
        axes = np.array([forearm, tangent, lift])
        modes = np.array([[axial, horizontal, vertical]
                          for axial in (-1, 0, 1) for horizontal in (-1, 0, 1) for vertical in (-1, 0, 1)
                          if horizontal or vertical])
        directions = _unit(modes @ axes)
        for amount in (.005, .010, .014, .018):
            for direction in directions:
                offset = best-original+amount*(self.active*falloff)[:, None]*direction
                offset *= np.minimum(1., .018/np.maximum(np.linalg.norm(offset, axis=1), 1e-8))[:, None]
                candidate = original+offset
                tree = self.tree(candidate)
                remaining = len(tree.overlap(distal))
                if remaining < count and len(tree.overlap(skin)) <= limit:
                    best, count = candidate, remaining
                if not count:
                    self.panel.write(best, coords, normals)
                    return
        if best is not original:
            self.panel.write(best, coords, normals)


class SelfContact(cloth_v16.SelfContact):
    def __init__(self, rest, panel, center, fitted, coat):
        super().__init__(rest, panel, center, fitted, coat)
        self.reference_centers = rest[panel.ids][self.faces].mean(1)

    def alternatives(self, points, pairs, radial):
        positions = self.faces[pairs]
        triangles = points[positions]
        normals = _unit(np.cross(triangles[:, :, 1]-triangles[:, :, 0],
                                 triangles[:, :, 2]-triangles[:, :, 0]))
        centers = triangles.mean(2)
        normal = normals[:, 0]
        other = normals[:, 1]*np.where((normal*normals[:, 1]).sum(1) < 0, -1., 1.)[:, None]
        normal = _unit(normal+other)
        gap = ((centers[:, 0]-centers[:, 1])*normal).sum(1)
        rest_delta = self.reference_centers[pairs[:, 0]]-self.reference_centers[pairs[:, 1]]
        rest_radius = (rest_delta*radial[positions[:, 0]].mean(1)).sum(1)
        posed_radius = (normal*radial[positions[:, 0]].mean(1)).sum(1)
        rest_order = np.where(abs(rest_radius*posed_radius) > .0008, rest_radius*posed_radius, gap)
        axes = [normal*np.where(order < 0, -1., 1.)[:, None] for order in (gap, rest_order)]
        edges = np.roll(triangles, -1, axis=2)-triangles
        edge_axes = np.cross(edges[:, 0, :, None], edges[:, 1, None, :]).reshape(-1, 9, 3)
        candidates = _unit(np.concatenate([normals, edge_axes], axis=1))
        centered = triangles-centers.mean(1)[:, None, None]
        support = np.einsum('pfvc,pac->pfva', centered, candidates)
        forward = support[:, 1].max(1)-support[:, 0].min(1)
        reverse = support[:, 0].max(1)-support[:, 1].min(1)
        cost = np.where(np.linalg.norm(candidates, axis=2) > .9, np.minimum(forward, reverse), np.inf)
        best = cost.argmin(1)
        row = np.arange(len(pairs))
        axes.append(candidates[row, best]*np.where(forward[row, best] < reverse[row, best], 1., -1.)[:, None])
        for axis in axes:
            projected = ((triangles-centers.mean(1)[:, None, None])*axis[:, None, None]).sum(3)
            limit = np.stack([projected[:, 1].max(1), -projected[:, 0].min(1)], 1)
            depth = limit[:, :, None] - projected*np.array([1., -1.])[None, :, None]
            weights = np.clip((depth+.0017)*.74, 0, .009)
            pull = axis[:, None, None]*np.array([1., -1.])[:, None, None]*weights[..., None]
            groups = self.seams[pairs].ravel()
            shift = np.zeros((len(self.panel.mass), 3), 'f')
            np.add.at(shift, groups, pull.reshape(-1, 3))
            shift /= np.bincount(groups, minlength=len(shift)).clip(1)[:, None]
            first, second = self.edges
            neighbors = np.zeros_like(shift)
            np.add.at(neighbors, first, shift[second])
            np.add.at(neighbors, second, shift[first])
            yield (self.anchored[:, None]*(.83*shift+.17*neighbors/self.count[:, None]))[self.panel.group]

    def refine(self, draped, current, outward, inner_weight, acceptable, emphasis):
        pairs = self.contacts(current)
        if not len(pairs):
            return current, 0
        panel = self.panel
        def strain(points):
            length = np.linalg.norm(points[panel.start]-points[panel.end], axis=1)
            excess = np.maximum(length-panel.length*1.08, 0)
            return np.array([excess.max(), excess.sum()])

        baseline = strain(current)
        maximum = baseline+[.0008, .004]
        for _ in range(2):
            start_count = len(pairs)
            for step, delta in enumerate(self.alternatives(current, pairs, outward)):
                if step and len(pairs) < start_count:
                    break
                inward = np.minimum((delta*outward).sum(1), 0)[:, None]
                delta -= outward*inward*inner_weight
                for gain in (1., .5):
                    offset = current+gain*delta-draped
                    offset *= np.minimum(1., .013/np.maximum(np.linalg.norm(offset, axis=1), 1e-8))[:, None]
                    candidate = draped+offset
                    remaining = self.contacts(candidate)
                    if len(remaining) < len(pairs) and (strain(candidate) <= maximum).all() and acceptable(candidate):
                        current, pairs = candidate, remaining
                        break
            if not len(pairs) or len(pairs) == start_count:
                break
        if emphasis > 0 and len(pairs) > 12:
            maximum = baseline+[.0018, .018]
            for _ in range(3):
                best, best_pairs = current, pairs
                deltas = (self.separation(current, pairs), *self.alternatives(current, pairs, outward))
                for delta in deltas:
                    radial = (delta*outward).sum(1)
                    protected = delta-outward*np.minimum(radial, 0)[:, None]*inner_weight
                    lifted = .42*protected+outward*np.maximum(radial, 0)[:, None]
                    for move, gain in ((protected, .45), (protected, 1.), (lifted, .68)):
                        offset = current+gain*emphasis*move-draped
                        offset *= np.minimum(1., .013/np.maximum(np.linalg.norm(offset, axis=1), 1e-8))[:, None]
                        candidate = draped+offset
                        remaining = self.contacts(candidate)
                        if len(remaining) < len(best_pairs) and (strain(candidate) <= maximum).all() and acceptable(candidate):
                            best, best_pairs = candidate, remaining
                        if len(best_pairs) < 5:
                            break
                    if len(best_pairs) < 5:
                        break
                if best is current:
                    break
                current, pairs = best, best_pairs
                if len(pairs) < 5:
                    break
        return current, len(pairs)


class Corrector(cloth_v16.Corrector):
    def __init__(self, obj):
        super().__init__(obj)
        mesh = obj.data
        rest = _array(mesh.vertices, 'co', 3)
        tris = _array(mesh.loop_triangles, 'vertices', 3, 'i')
        slots = _array(mesh.loop_triangles, 'material_index', 1, 'i').ravel()
        index = 0 if self.fitted else 1 if self.coat else 2
        self.self_contact = SelfContact(rest, self.hem, self.center, self.fitted, self.coat)
        self.obstacles = [Surface(tris[slots == (54, 42, 54)[index]]),
                          Surface(tris[np.isin(slots, ([10], [4, 48], [10, 62])[index])])]
        self.cuff_contact = []
        if self.fitted:
            lateral = rest[tris, 0].mean(1)
            for sign, panel, (_, distal) in zip((1, -1), self.cuffs, cloth_v11.groups(index, rest, tris, slots)):
                skin = tris[(slots == 8) & (sign*lateral > .29)]
                self.cuff_contact.append(CuffContact(rest, panel, skin, distal, sign))

    def skirt(self, original, projected, outward):
        draped = self.hem.drape(original, projected)
        inner_weight = _smooth(self.edge*1.5)
        current, self.contact_counts = self.self_contact.solve(original, draped, outward, inner_weight)
        if not self.contact_counts[1]:
            return current
        obstacles = None
        limit = None
        faces = self.hem.faces.tolist()

        def counts(points):
            tree = BVHTree.FromPolygons(points.tolist(), faces, all_triangles=True)
            return np.array([len(tree.overlap(other)) for other in obstacles])

        def acceptable(points):
            nonlocal obstacles, limit
            if obstacles is None:
                obstacles = [surface.tree(self.coordinates) for surface in self.obstacles]
                limit = counts(current)
            return (counts(points) <= limit).all()

        emphasis = max(float(_smooth(min(self.frame-first, last-self.frame)/20))
                       for first, last in ((7554, 7658), (9480, 9580), (11156, 11468)))
        result, remaining = self.self_contact.refine(draped, current, outward, inner_weight, acceptable, emphasis)
        self.contact_counts = (self.contact_counts[0], remaining)
        return result

    def apply(self, coords, graph, normals=None):
        self.frame = graph.scene_eval.frame_current_final
        self.coordinates = coords
        try:
            super().apply(coords, graph, normals)
        finally:
            self.coordinates = None
        if self.cuff_contact:
            bones = self.arm.evaluated_get(graph).pose.bones
            for cuff, side in zip(self.cuff_contact, ('.L', '.R')):
                joints = np.array([bones[part+side].head for part in ('ひじ', '手首', '中指１')], 'f')
                axes = _unit(np.diff(joints, axis=0))
                if side == '.R':
                    cuff.ease_fold(coords, axes[0], self.frame, normals)
                cuff.apply(coords, axes, normals)


def install(concert):
    cloth_v3.install(concert)
    for performer in concert.cast:
        performer._cloth_v3 = Corrector(performer.obj)
