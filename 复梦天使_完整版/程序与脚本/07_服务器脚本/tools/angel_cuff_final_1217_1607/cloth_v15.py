import numpy as np
from mathutils.bvhtree import BVHTree

import cloth_v3
import cloth_v10
import cloth_v11
import dance_physics as physics
from cloth_v3 import _array, _smooth, _unit


def tune(names, joints):
    for name, joint in zip(names, joints):
        kind = physics._kind(name)
        if kind == 'skirt':
            joint[13] = 1.05*np.sqrt(joint[12])
            joint[14] *= .92
        elif kind in ('hair', 'tail', 'pendant'):
            joint[13] = max(joint[13], .94*np.sqrt(joint[12]))
            joint[14] *= 1.06 if kind == 'hair' else .96


class Hem(cloth_v10.Hem):
    def __init__(self, scene, arm, frames):
        super().__init__(scene, arm, frames)
        fps = scene.render.fps/scene.render.fps_base
        motion = physics._Motion(arm, frames)
        rotation = motion.transform('下半身')[0]
        velocity = cloth_v10._derivative(motion.point('下半身'), fps)
        acceleration = cloth_v10._derivative(velocity, fps)
        local = physics._rotate(rotation.swapaxes(1, 2), acceleration)
        response = np.zeros_like(self.wave)
        response[:, :2] = -.085*np.tanh(local[:, :2]/8)
        response[:, 2] = .055*np.tanh(-local[:, 2]/9)
        self.wave += cloth_v10._spring(response, fps)
        self.delay *= .85


class Skirt(cloth_v11.Panel):
    def __init__(self, rest, faces):
        super().__init__(rest, faces)
        _, group = np.unique(rest[self.ids].round(5), axis=0, return_inverse=True)
        self.group = group.ravel()
        self.first = self.group[self.start]
        self.second = self.group[self.end]
        self.mass = .22*np.bincount(np.concatenate([self.first, self.second])).astype('f')

    def drape(self, shell, projected):
        contact = projected-shell
        outward = contact/np.maximum(np.linalg.norm(contact, axis=1, keepdims=True), .001)
        points = projected.copy()
        for iteration in range(8):
            delta = points[self.end]-points[self.start]
            length = np.linalg.norm(delta, axis=1)
            excess = length-1.08*self.length
            active = excess > 0
            if not active.any():
                break
            amount = np.minimum(excess[active], .022)
            pull = delta[active]*(amount/length[active])[:, None]
            first, second = self.first[active], self.second[active]
            changes = np.zeros((len(self.mass), 3), 'f')
            np.add.at(changes, first, pull)
            np.add.at(changes, second, -pull)
            weights = self.mass.copy()
            effort = np.minimum(amount/.004, 1.)
            np.add.at(weights, first, effort)
            np.add.at(weights, second, effort)
            points += (.68*changes/weights[:, None])[self.group]
            inward = ((projected-points)*outward).sum(1)
            points += outward*np.maximum(inward-.002, 0)[:, None]
        return points


class Sleeve(cloth_v11.Panel):
    def __init__(self, rest, faces, skin, cutoff, clearance):
        super().__init__(rest, faces)
        self.clearance = clearance
        lateral = abs(rest[self.ids, 0])
        self.active = np.flatnonzero(lateral > cutoff)
        self.weight = _smooth((lateral[self.active]-cutoff)/.022)
        tree = BVHTree.FromPolygons(rest.tolist(), skin.tolist(), all_triangles=True)
        self.contact = skin[[tree.find_nearest(point)[2] for point in rest[self.ids[self.active]]]]

    def apply(self, coords, normals):
        points = coords[self.ids]
        surface = coords[self.contact]
        normal = _unit(np.cross(surface[:, 1]-surface[:, 0], surface[:, 2]-surface[:, 0]))
        if self.clearance is not None:
            self.relax(points)
            gap = ((points[self.active]-surface[:, 0])*normal).sum(1)
            offset = self.weight*np.clip(self.clearance-gap, 0, .006)
            points[self.active] += normal*offset[:, None]
            self.relax(points)
            self.relax(points)
        else:
            for iteration in range(3):
                gap = ((points[self.active]-surface[:, 0])*normal).sum(1)
                offset = self.weight*np.clip(.0045-gap, 0, .0035)
                points[self.active] += normal*offset[:, None]
                self.relax(points)
        self.write(points, coords, normals)


class Corrector(cloth_v3.Corrector):
    def __init__(self, obj):
        super().__init__(obj, {'dance_version': 15})
        rest = _array(obj.data.vertices, 'co', 3)
        tris = _array(obj.data.loop_triangles, 'vertices', 3, 'i')
        slots = _array(obj.data.loop_triangles, 'material_index', 1, 'i').ravel()
        index = 0 if self.fitted else 1 if self.coat else 2
        self.hem = Skirt(rest, self.faces)
        self.cuffs = []
        for sign, (sleeve, fingers) in zip((1, -1), cloth_v11.groups(index, rest, tris, slots)):
            clearance = None
            if index == 0:
                fingers = tris[(slots == 8) & (sign*rest[tris, 0].mean(1) > .44)]
                clearance = .006 if sign == 1 else .001
            self.cuffs.append(Sleeve(rest, sleeve, fingers, (.47, .35, .402)[index], clearance))
        self.inner = np.unique(tris[slots == (54, 42, 54)[index]])
        self.waist = rest[self.hem.ids]-self.center
        self.edge = _smooth((self.waist[:, 2:]+.12)/.10)*_smooth((.16-self.waist[:, 2:])/.045)
        radial = self.waist.copy()
        radial[:, 2] = 0
        self.radial = _unit(radial)
        bins = 36
        angles = np.arange(bins, dtype='f')*(2*np.pi/bins)
        self.axes = np.column_stack([np.cos(angles), np.sin(angles)])
        angle = np.arctan2(radial[:, 1], radial[:, 0])*(bins/(2*np.pi))
        self.bin_left = np.floor(angle).astype(int) % bins
        self.bin_right = (self.bin_left+1) % bins
        self.mix = angle-np.floor(angle)

    def skirt(self, original, projected, outward):
        return self.hem.drape(original, projected)

    def apply(self, coords, graph, normals=None):
        original = coords[self.hem.ids]
        super().apply(coords, graph)
        bones = self.arm.evaluated_get(graph).pose.bones
        pelvis = np.asarray(bones['下半身'].matrix @ self.inverse_bind, 'f')
        origin = pelvis[:3, 3]+pelvis[:3, :3] @ self.center
        shell = coords[self.hem.ids]
        body = (coords[self.inner]-origin) @ pelvis[:3, :3]
        local = (shell-origin) @ pelvis[:3, :3]
        limit = np.full(len(local), -1., 'f')
        for center in np.arange(-.10, .20, .025):
            band = abs(body[:, 2]-center) < .023
            if not band.any():
                continue
            support = (self.axes @ body[band, :2].T).max(1)
            extent = support[self.bin_left]+self.mix*(support[self.bin_right]-support[self.bin_left])
            limit = np.maximum(limit, extent-1.3*abs(local[:, 2]-center))
        gap = (local*self.radial).sum(1)-limit
        distance = np.clip(.006-gap, 0, .010)[:, None]*self.edge
        outward = self.radial @ pelvis[:3, :3].T
        projected = shell+outward*distance
        points = self.skirt(original, projected, outward)
        self.hem.write(points, coords, normals)
        for cuff in self.cuffs:
            cuff.apply(coords, normals)


def install(concert):
    cloth_v3.install(concert)
    for performer in concert.cast:
        performer._cloth_v3 = Corrector(performer.obj)
