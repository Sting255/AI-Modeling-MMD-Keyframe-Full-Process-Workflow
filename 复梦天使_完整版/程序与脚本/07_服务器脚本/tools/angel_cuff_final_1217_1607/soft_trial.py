import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

import dance_physics as physics
import native_cloth
from native_cloth import peak_excess, _smooth, _unit
from native_physics import Motion


def response(points, frequency, damping, bound):
    filtered = np.pad(points, ((4, 4), (0, 0)), mode='edge')
    for step in range(4):
        filtered = (filtered[:-2]+2*filtered[1:-1]+filtered[2:])*.25
    force = -np.gradient(np.gradient(filtered, axis=0), axis=0)*3600
    force = 20*np.tanh(force/20)
    omega = frequency*2*np.pi
    velocity = np.zeros(3)
    offset = np.zeros(3)
    result = np.zeros_like(force)
    for frame in range(1, len(force)):
        for substep in range(1, 7):
            drive = force[frame-1]+(force[frame]-force[frame-1])*(substep/6)
            velocity += (drive-omega**2*offset-2*damping*omega*velocity)/360
            offset += velocity/360
        result[frame] = bound*np.tanh(offset/bound)
    return result


def bake(obj, frames):
    arm = obj.find_armature()
    motion = Motion(arm, frames)
    bag = physics._bag(arm)
    linear = bpy.types.Keyframe.bl_rna.properties['interpolation'].enum_items['LINEAR'].value
    modes = np.full(len(frames), linear, dtype='i')
    for name in ('胸.L', '胸.R'):
        bone = arm.pose.bones[name]
        path = bone.path_from_id('location')
        if path in motion.curves or bone.bone.use_connect:
            raise ValueError((arm.name, name, 'location unavailable'))
        world = response(motion.point(name), 4.1, .57, .012)
        basis = motion.transform(bone.parent.name)[0] @ np.asarray(bone.bone.matrix_local)[:3, :3]
        delta = physics._rotate(basis.swapaxes(1, 2), world*[.38, .38, .68])
        print('Secondary mm', obj.name, name, np.percentile(np.linalg.norm(delta, axis=1)*1000, [50,95,100]), flush=True)
        for axis in range(3):
            curve = bag.fcurves.new(path, index=axis, group_name='物理 · 惯性')
            keys = curve.keyframe_points
            keys.add(len(frames))
            keys.foreach_set('co', np.column_stack((frames, delta[:, axis])).astype('f').ravel())
            keys.foreach_set('interpolation', modes)
            curve.update()
    arm.animation_data.action.update_tag()
    arm.update_tag()
    drift = response(motion.point('下半身'), 3.2, .62, .017)
    return physics._rotate(motion.cache[None][0].swapaxes(1, 2), drift*[.44,.44,.32]).astype('f')


def tree(panel, points):
    return BVHTree.FromPolygons(points.tolist(), panel.faces.tolist(), all_triangles=True)


class Trial(native_cloth.Corrector):
    def separate(self, panel, coords, normals, targets, guards, rest):
        points = coords[panel.ids]
        surface = tree(panel, points)
        pairs = [surface.overlap(body) for body in targets]
        if not any(pairs):
            return
        limit = np.array([len(group) for group in pairs])
        safety = [len(surface.overlap(body)) for body in guards]
        maximum = peak_excess(panel, points)+.00045
        folds = len(self.self_contact.contacts(points)) if panel is self.hem else None
        best = points
        for body, group in zip(targets, pairs):
            if not group:
                continue
            patch = np.unique(panel.faces[np.asarray(group)[:, 0]])
            sampled = patch[::max(1,len(patch)//12)]
            vectors = np.array([body.find_nearest(points[key])[1] for key in sampled], 'f')
            distance = np.linalg.norm(rest[:, None]-rest[sampled], axis=2)
            influence = _smooth(1.-distance/.055)
            field = _unit(influence @ vectors)*influence.max(1, keepdims=True)
            for amount in (.001, .002, .0035, .005):
                candidate = points+amount*field
                if peak_excess(panel, candidate)>maximum:
                    continue
                trial = tree(panel, candidate)
                counts = np.array([len(trial.overlap(other)) for other in targets])
                if (counts>limit).any() or not (counts<limit).any():
                    continue
                if any(len(trial.overlap(other))>cap for other,cap in zip(guards,safety)):
                    continue
                if folds is not None and len(self.self_contact.contacts(candidate))>folds:
                    continue
                best,limit = candidate,counts
                if not counts.any():
                    break
        if best is not points:
            panel.write(best, coords, normals)

    def apply(self, coords, graph, normals=None):
        super().apply(coords, graph, normals)
        if self.priming:
            return
        obstacles = [body.tree(coords) for body in self.obstacles]
        self.separate(self.hem, coords, normals, obstacles, [], self.waist)
        points = coords[self.hem.ids]
        shift = self.drift[int(self.last)-1]
        weight = _smooth((.045-self.waist[:, 2:])/.19)
        outward = self.radial @ self.pelvis.T
        move = weight*(shift+outward*np.linalg.norm(shift)*.45)
        original = tree(self.hem, points)
        limits = [len(original.overlap(body)) for body in obstacles]
        folds = len(self.self_contact.contacts(points))
        for scale in (1., .5, .25):
            candidate = points+scale*move
            if peak_excess(self.hem, candidate)>peak_excess(self.hem, points)+.00035:
                continue
            trial = tree(self.hem, candidate)
            if any(len(trial.overlap(body))>cap for body,cap in zip(obstacles,limits)):
                continue
            if len(self.self_contact.contacts(candidate))<=folds:
                self.hem.write(candidate, coords, normals)
                break
        hands = [hand.tree(coords) for hand in self.hands]
        for index,panel in enumerate(self.cuffs):
            other = self.cuffs[1-index]
            self.separate(panel, coords, normals, [self.forearms[index].tree(coords)],
                          hands+[tree(other,coords[other.ids])], self.cuff_rest[index])


def install(concert):
    native_cloth.Corrector = Trial
    native_cloth.install(concert)
    frames = np.arange(1, concert.scene.frame_end+1)
    for performer in concert.cast:
        performer._cloth_v3.drift = bake(performer.obj, frames)
