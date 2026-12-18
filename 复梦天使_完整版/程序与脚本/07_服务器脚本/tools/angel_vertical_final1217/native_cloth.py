"""Call install(concert) once before concert.render. No changes to scene meshes."""

from functools import wraps

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

import cloth_v3
import cloth_v11
import cloth_v15
import cloth_v17
from cloth_v3 import _array, _smooth, _unit


def peak_excess(panel, points):
    lengths = np.linalg.norm(points[panel.start]-points[panel.end], axis=1)
    return np.maximum(lengths-1.08*panel.length, 0).max()


class Corrector(cloth_v17.Corrector):
    def __init__(self, obj):
        super().__init__(obj)
        self.last = None
        self.priming = False
        self.history = {}
        self.faces_local = self.hem.faces.tolist()
        mesh = obj.data
        rest = _array(mesh.vertices, 'co', 3)
        tris = _array(mesh.loop_triangles, 'vertices', 3, 'i')
        slots = _array(mesh.loop_triangles, 'material_index', 1, 'i').ravel()
        index = 0 if self.fitted else 1 if self.coat else 2
        lateral = rest[tris, 0].mean(1)
        self.hands = []
        self.forearms = []
        self.cuff_weights = []
        self.cuff_rest = []
        for sign, panel, (_, hand) in zip((1, -1), self.cuffs, cloth_v11.groups(index, rest, tris, slots)):
            distance = sign*lateral
            arm = tris[(slots == (8, 6, 6)[index]) & (distance > (.29, .21, .23)[index]) &
                       (distance <= (.516, .399, .466)[index])]
            self.hands.append(cloth_v17.Surface(hand))
            self.forearms.append(cloth_v17.Surface(arm))
            offset = sign*rest[panel.ids, 0:1]-(.47, .35, .402)[index]
            self.cuff_weights.append(_smooth((offset+.045)/.060))
            self.cuff_rest.append(rest[panel.ids])
        height = self.waist[:, 2:]
        self.waist_weight = _smooth((height-.015)/.06)*_smooth((.17-height)/.05)
        if self.coat:
            self.side_patches = []
            for sign, sleeve in zip((1, -1), self.cuff_rest):
                center = np.array([sign*.207, .018, .146], 'f')
                distance = np.linalg.norm(self.waist-center, axis=1)
                extension = np.linalg.norm(sleeve-self.center-center, axis=1)
                self.side_patches.append((distance < .012, _smooth((.09-distance)/.07)[:, None],
                                          _smooth((.09-extension)/.07)[:, None]))

    def side_clearance(self, original, skin):
        offset = np.zeros_like(original)
        sleeves = []
        for region, weight, extension in self.side_patches:
            sleeves.append(np.zeros_like(extension))
            if not region.any():
                continue
            center = original[region].mean(0)
            nearest, normal, _, distance = skin.find_nearest(center)
            if distance > .025:
                continue
            direction = np.asarray(normal, 'f')
            gap = np.dot(center-nearest, direction)
            shift = direction*np.clip(.007-gap, 0., .014)
            offset += weight*shift
            sleeves[-1] = extension*shift
        return offset, sleeves

    def finish_hem(self, coords, normals):
        original = coords[self.hem.ids]
        trees = [surface.tree(coords) for surface in self.obstacles]

        def hits(points):
            cloth = BVHTree.FromPolygons(points.tolist(), self.faces_local, all_triangles=True)
            return [cloth.overlap(tree) for tree in trees]

        if self.coat:
            offset, sleeves = self.side_clearance(original, trees[1])
            if not offset.any():
                return
            moves = ((gain*offset, gain) for gain in (1., 1.15))
        else:
            outward = self.radial @ self.pelvis.T
            moves = ((amount*self.waist_weight*outward, 0.) for amount in (.002, .004, .006, .009))
        limit = np.array(list(map(len, hits(original))))
        if not self.coat and not limit.any():
            return
        best = original
        max_excess = peak_excess(self.hem, original)+.0008
        for move, gain in moves:
            candidate = original+move
            if peak_excess(self.hem, candidate) > max_excess:
                if self.coat:
                    continue
                projected = candidate.copy()
                self.hem.relax(candidate)
                group = self.hem.group
                shifts = np.zeros((len(self.hem.mass), 3), 'f')
                np.add.at(shifts, group, candidate-projected)
                candidate = projected+(shifts/np.bincount(group)[:, None])[group].astype('f')
                if peak_excess(self.hem, candidate) > max_excess:
                    continue
            counts = np.array(list(map(len, hits(candidate))))
            if (counts > limit).any() or (limit.any() and not (counts < limit).any()):
                continue
            if self.coat and any(peak_excess(panel, coords[panel.ids]+gain*shift) >
                                 peak_excess(panel, coords[panel.ids])+.0008
                                 for panel, shift in zip(self.cuffs, sleeves)):
                continue
            remaining = len(self.self_contact.contacts(candidate))
            if remaining <= self.contact_counts[1]:
                best, limit = candidate, counts
                best_gain = gain
                self.contact_counts = self.contact_counts[0], remaining
                if not counts.any():
                    break
        if best is not original:
            if self.coat:
                for panel, shift in zip(self.cuffs, sleeves):
                    panel.write(coords[panel.ids]+best_gain*shift, coords, normals)
            self.hem.write(best, coords, normals)

    def finish_cuff(self, index, coords, normals, elbow, wrist, basis, frame):
        panel = self.cuffs[index]
        original = coords[panel.ids]
        faces = panel.faces.tolist()
        trees = [surface.tree(coords) for surface in
                 (self.forearms[index], self.hands[index], self.hands[1-index])]

        def hits(points):
            cloth = BVHTree.FromPolygons(points.tolist(), faces, all_triangles=True)
            return [cloth.overlap(tree) for tree in trees]

        pairs = hits(original)
        limit = np.array(list(map(len, pairs)))
        axis = _unit(wrist-elbow)
        if self.fitted:
            event, center, vector, radius = (
                (9790, [.417895, .016025, 1.19405], [-.0069282]*3, .065),
                (3846, [-.55055, .027057, 1.066533], [0., .002, .002], .050)
            )[index]
            if abs(frame-event) < 5:
                influence = _smooth(1.-abs(frame-event)/5.)
                if index == 1:
                    influence = float(frame in (3845, 3846))
                    if frame == 3845:
                        vector = [0., 0., .002]
                distance = np.linalg.norm(self.cuff_rest[index]-center, axis=1, keepdims=True)
                weight = _smooth((radius-distance)/(radius-.018))
                candidate = original+influence*weight*(basis@vector)
                counts = np.array(list(map(len, hits(candidate))))
                if (influence and peak_excess(panel, candidate) <= peak_excess(panel, original)+.0008
                        and (counts <= limit).all()):
                    panel.write(candidate, coords, normals)
                    return
        if self.fitted and index == 1 and 567 < frame < 633:
            envelope = np.interp(frame, [567, 571, 573, 574, 576, 580, 616, 618, 627, 628, 633],
                                 [0., .10, .20, .40, .90, 1., 1., .95, .30, .10, 0.])
            distance = np.linalg.norm(self.cuff_rest[index]-[-.5532, .0308, 1.065], axis=1, keepdims=True)
            influence = _smooth((.058-distance)/.044)
            lateral = -.8660254*basis[:, 0]-.5*basis[:, 2]
            candidate = original + .026*envelope*influence*(lateral-axis)
            counts = np.array(list(map(len, hits(candidate))))
            if (peak_excess(panel, candidate) <= peak_excess(panel, original)+.0008
                    and (counts <= limit).all()):
                panel.write(candidate, coords, normals)
                return
        if not limit[:2].any():
            return
        offset = original-wrist
        radial = offset-(offset @ axis)[:, None]*axis
        radial /= np.maximum(np.linalg.norm(radial, axis=1, keepdims=True), .025)
        weight = self.cuff_weights[index]
        max_excess = peak_excess(panel, original)+.0008
        if pairs[1]:
            touched = np.unique(panel.faces[np.asarray(pairs[1])[:, 0]])
            rest = self.cuff_rest[index]
            distance = np.linalg.norm(rest-rest[touched].mean(0), axis=1, keepdims=True)
            local = weight*_smooth((.085-distance)/.06)
            best = original
            hand_limit = limit[1]
            for amount in (.004, .008, .012, .016):
                candidate = original-amount*local*axis
                if peak_excess(panel, candidate) > max_excess:
                    continue
                result = np.array(list(map(len, hits(candidate))))
                if (result <= limit).all() and result[1] < hand_limit:
                    best, hand_limit = candidate, result[1]
                    if not result[1]:
                        break
            if best is not original:
                panel.write(best, coords, normals)
                return
        amount = .008 if self.coat else .004 if self.fitted else .005
        moves = (.55*radial-axis, -axis, -.5*axis) if self.coat else (-axis, -.5*axis)
        for move in moves:
            candidate = original+amount*weight*move
            if peak_excess(panel, candidate) > max_excess:
                continue
            result = np.array(list(map(len, hits(candidate))))
            if (result <= limit).all() and (result < limit).any():
                panel.write(candidate, coords, normals)
                break

    def clear_forearm(self, index, coords, normals, elbow, wrist, basis):
        if not (self.fitted or self.coat):
            return
        panel = self.cuffs[index]
        original = coords[panel.ids]
        faces = panel.faces.tolist()
        other = self.cuffs[1-index]
        arm = self.forearms[index].tree(coords)
        surface = BVHTree.FromPolygons(original.tolist(), faces, all_triangles=True)
        intersections = surface.overlap(arm)
        count = len(intersections)
        obstacles = [hand.tree(coords) for hand in self.hands]
        caught = surface.overlap(obstacles[index])
        if not count and not caught:
            return
        obstacles.append(BVHTree.FromPolygons(coords[other.ids].tolist(), other.faces.tolist(), all_triangles=True))
        limits = [len(surface.overlap(tree)) for tree in obstacles]
        maximum = peak_excess(panel, self.before_cuffs[index])+.0008
        if caught:
            rest = self.cuff_rest[index]
            center = rest[panel.faces[np.asarray(caught)[:, 0]]].mean((0, 1))
            distance = np.linalg.norm(rest-center, axis=1, keepdims=True)
            influence = _smooth((.066-distance)/.046)
            directions = np.array([[0, -1, 0], [-1, -1, 0], [1, -1, 0], [0, -1, 1],
                                   [0, -1, -1], [1, -1, 1], [-1, -1, -1],
                                   [-1, -1, 1], [1, -1, -1]], 'f')
            trials = [(directions, influence, (.002, .004, .006, .008, .001, .003))]
            if self.fitted:
                modes = np.array([[horizontal, axial, vertical] for horizontal in (-1, 0, 1)
                                  for axial in (0, 1, -2) for vertical in (-1, 0, 1)
                                  if horizontal or vertical or axial], 'f')
                trials.append((modes, influence, (.001, .002, .004, .006, .009)))
                trials.append((np.vstack((directions, modes)), _smooth((.033-distance)/.027),
                               (.0005, .0015, .003, .0045, .006)))
                trials.append((modes, _smooth((.045-distance)/.037), (.002,)))
            for vectors, weight, amounts in trials:
                for amount in amounts:
                    for direction in _unit(vectors) @ basis.T:
                        candidate = original+amount*weight*direction
                        if peak_excess(panel, candidate) > maximum:
                            continue
                        cloth = BVHTree.FromPolygons(candidate.tolist(), faces, all_triangles=True)
                        if (not cloth.overlap(obstacles[index]) and len(cloth.overlap(arm)) <= count
                                and all(len(cloth.overlap(tree)) <= limit for tree, limit in zip(obstacles, limits))):
                            panel.write(candidate, coords, normals)
                            return
        if not count:
            return
        axis = _unit(wrist-elbow)
        offset = original-wrist
        radial = offset-(offset @ axis)[:, None]*axis
        if self.coat:
            direction = basis @ np.array([-1., -1., 2*index-1], 'f')
            moves = (.0045*direction, .003*direction, .0015*direction)
        else:
            direction = _unit(radial)
            moves = (.002*direction-.003*axis, .001*direction-.002*axis, .001*direction)
        rest = self.cuff_rest[index]
        patch = np.unique(panel.faces[np.asarray(intersections)[:, 0]])
        center = rest[patch].mean(0)
        distance = np.linalg.norm(rest-center, axis=1, keepdims=True)
        weight = _smooth((.082-distance)/.057)
        normal = _unit(np.asarray(arm.find_nearest(original[patch].mean(0))[1], 'f'))
        local = tuple(weight*amount*normal for amount in (.002, .004, .006))
        best = original
        for move in (*[self.cuff_weights[index]*step for step in moves], *local):
            candidate = original+move
            if peak_excess(panel, candidate) > maximum:
                continue
            cloth = BVHTree.FromPolygons(candidate.tolist(), faces, all_triangles=True)
            remaining = len(cloth.overlap(arm))
            if remaining < count and all(len(cloth.overlap(tree)) <= limit
                                         for tree, limit in zip(obstacles, limits)):
                best, count = candidate, remaining
                if not count:
                    break
        if best is not original:
            panel.write(best, coords, normals)

    def stabilize(self, panel, original, points, basis, outward):
        correction = points - original
        previous = self.history.get(panel)
        self.history[panel] = correction @ basis
        if previous is None:
            return points
        delta = .36 * (previous @ basis.T - correction)
        delta *= np.minimum(1., .0015 / np.maximum(np.linalg.norm(delta, axis=1, keepdims=True), 1e-8))
        delta -= outward * np.minimum((delta * outward).sum(1, keepdims=True), 0.)
        return points + delta

    def skirt(self, original, projected, outward):
        draped = self.hem.drape(original, projected)
        draped = self.stabilize(self.hem, original, draped, self.pelvis, outward)
        if self.priming:
            return draped
        weight = _smooth(self.edge * 1.5)
        current, self.contact_counts = self.self_contact.solve(original, draped, outward, weight)
        initial, remaining = self.contact_counts
        if not remaining:
            return current
        obstacles = [surface.tree(self.coordinates) for surface in self.obstacles]

        def counts(points):
            tree = BVHTree.FromPolygons(points.tolist(), self.faces_local, all_triangles=True)
            return np.array([len(tree.overlap(other)) for other in obstacles])

        limit = counts(current)
        emphasis = float(_smooth((remaining - 12) / 18))
        result, remaining = self.self_contact.refine(
            draped, current, outward, weight, lambda points: (counts(points) <= limit).all(), emphasis)
        self.hem_outward = outward
        self.contact_counts = initial, remaining
        return result

    def ease_hem(self, coords, normals, maximum):
        if not self.contact_counts[1]:
            return
        current = coords[self.hem.ids]
        obstacles = [surface.tree(coords) for surface in self.obstacles]

        def counts(points):
            tree = BVHTree.FromPolygons(points.tolist(), self.faces_local, all_triangles=True)
            return np.array([len(tree.overlap(other)) for other in obstacles])

        limit = counts(current)
        def acceptable(points):
            return peak_excess(self.hem, points) <= maximum and (counts(points) <= limit).all()

        result, remaining = self.self_contact.refine(
            current, current, self.hem_outward, _smooth(self.edge*1.5), acceptable, 0.)
        if remaining:
            limit = counts(result)
            result, remaining = self.self_contact.refine(
                current, result, self.hem_outward, _smooth(self.edge*.8), acceptable, .55)
        if remaining < self.contact_counts[1]:
            self.hem.write(result, coords, normals)
            self.contact_counts = self.contact_counts[0], remaining

    def prime(self, mesh, graph):
        self.priming = True
        self.last = None
        try:
            self.apply(_array(mesh.vertices, 'co', 3), graph)
        finally:
            self.priming = False

    def apply(self, coords, graph, normals=None):
        frame = graph.scene_eval.frame_current_final
        if self.last is None or frame != self.last + 1:
            self.history.clear()
        bones = self.arm.evaluated_get(graph).pose.bones
        self.pelvis = np.asarray(bones['下半身'].matrix @ self.inverse_bind, 'f')[:3, :3]
        original = [coords[panel.ids] for panel in self.cuffs]
        self.coordinates = coords
        try:
            cloth_v15.Corrector.apply(self, coords, graph, normals)
        finally:
            self.coordinates = None
        for index, (panel, side) in enumerate(zip(self.cuffs, ('.L', '.R'))):
            basis = np.asarray(bones['ひじ' + side].matrix, 'f')[:3, :3]
            if self.cuff_contact:
                contact = self.cuff_contact[index]
                joints = np.array([bones[part + side].head for part in ('ひじ', '手首', '中指１')], 'f')
                contact.apply(coords, _unit(np.diff(joints, axis=0)), normals)
            skin = coords[panel.contact]
            outward = np.zeros_like(original[index])
            outward[panel.active] = _unit(np.cross(skin[:, 1] - skin[:, 0], skin[:, 2] - skin[:, 0]))
            current = coords[panel.ids]
            points = self.stabilize(panel, original[index], current, basis, outward)
            if points is current:
                continue
            if self.cuff_contact:
                before, after = contact.tree(current), contact.tree(points)
                obstacles = (contact.distal.tree(coords), contact.skin.tree(coords))
                if any(len(after.overlap(body)) > len(before.overlap(body)) for body in obstacles):
                    continue
            panel.write(points, coords, normals)
        if not self.priming:
            maximum = peak_excess(self.hem, coords[self.hem.ids])+.0008
            self.finish_hem(coords, normals)
            self.ease_hem(coords, normals, maximum)
            self.before_cuffs = [coords[panel.ids] for panel in self.cuffs]
            for index, side in enumerate(('.L', '.R')):
                joints = np.array([bones[part+side].head for part in ('ひじ', '手首')], 'f')
                basis = np.asarray(bones['ひじ'+side].matrix, 'f')[:3, :3]
                self.finish_cuff(index, coords, normals, *joints, basis, frame)
            for index, side in enumerate(('.L', '.R')):
                joints = np.array([bones[part+side].head for part in ('ひじ', '手首')], 'f')
                basis = np.asarray(bones['ひじ'+side].matrix, 'f')[:3, :3]
                self.clear_forearm(index, coords, normals, *joints, basis)
        self.last = frame


def install(concert):
    """Prime the preceding raw correction before each seek, including segment starts."""
    if getattr(concert, '_native_cloth', False):
        return
    cloth_v3.install(concert)
    for performer in concert.cast:
        performer._cloth_v3 = Corrector(performer.obj)
    scene = concert.scene
    first = scene.get('native_physics_start', scene.frame_start)
    render = concert.render

    @wraps(render)
    def continuous(frame, *args, **kwargs):
        if frame > first and any(item._cloth_v3.last != frame - 1 for item in concert.cast):
            scene.frame_set(frame - 1)
            graph = bpy.context.evaluated_depsgraph_get()
            for item in concert.cast:
                mesh = item.obj.evaluated_get(graph).data
                item._cloth_v3.prime(mesh, graph)
        return render(frame, *args, **kwargs)

    concert.render = continuous
    concert._native_cloth = True
