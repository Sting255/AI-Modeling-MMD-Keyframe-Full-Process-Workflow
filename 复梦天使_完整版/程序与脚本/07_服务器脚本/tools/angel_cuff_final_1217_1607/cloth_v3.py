"""Concert cast cloth pass. Call bake(scene, arms) after retiming."""

from collections import Counter
from pathlib import Path
import tempfile
import time

import numpy as np

import dance_physics as physics


CHECK = Path(__file__).resolve().parents[1] / '制作' / '动作' / '第三版' / '衣物检查'


def _smooth(values):
    amount = np.clip(values, 0., 1.)
    return amount * amount * (3. - 2. * amount)


def _unit(values):
    return values / np.maximum(np.linalg.norm(values, axis=-1, keepdims=True), 1.e-8)


def _skirt(arm, frames, names, values, response=None):
    motion = physics._Motion(arm, frames)
    bones = arm.data.bones
    fitted = 'スカート_0_0' in bones
    coat = 'Ctr_L_SkirtA_01' in bones
    anchor = '上半身1' if coat else '上半身'
    inverse = motion.transform(anchor)[0].transpose(0, 2, 1)
    legs = []
    for side in ('.L', '.R'):
        hip = motion.point('足' + side)
        knee = motion.point('ひざ' + side)
        legs.append(_unit(physics._rotate(inverse, knee - hip)))
    center = np.asarray(bones['足.L'].head_local) * [0., 1., 1.]
    for index, name in enumerate(names):
        if physics._kind(name) != 'skirt':
            continue
        bone = bones[name]
        rotation = values[:, index]
        if response is None:
            rotation[:, 1:] *= .17 if fitted else .35
        else:
            rotation[:, 1:] *= .28 if fitted else .48
        rotation[:] = _unit(rotation)
        if '_Mot_' in name:
            continue
        if fitted:
            level = int(name.split('_')[1])
            weight = {2: .15, 3: .32, 4: .35, 5: .18}.get(level, 0.)
        elif coat:
            level = int(name[-2:])
            weight = (.12, .67, .21, 0.)[level-1] if 'SkirtA' in name or '_F_' in name else (.53, .47, 0.)[level-1]
        else:
            level = int(name[-2:])
            weight = (.24, .76, 0.)[level-1]
        if not weight and response is None:
            continue
        point = np.asarray(bone.head_local) - center
        normal = _unit(point[:2] * [.70, 1.])
        lift = np.zeros(len(frames))
        for direction, sign in zip(legs, (1., -1.)):
            forward = direction[:, :2] @ normal
            angle = np.arctan2(forward, np.maximum(.18, -direction[:, 2]))
            influence = .30 + .70 * _smooth((sign * normal[0] + .75) / 1.05)
            slack = .08 if fitted else .34 if coat else .51
            lift = np.maximum(lift, (angle - slack) * influence)
        lift = np.minimum(lift, 1.3) * (.85 if fitted else .96) + (.048 if fitted else .022)
        lift[1:-1] = .25 * (lift[:-2] + 2. * lift[1:-1] + lift[2:])
        axis = np.array([normal[1], -normal[0], 0.]) @ np.asarray(bone.matrix_local)[:3, :3]
        rotation[:, 1:] += np.tan(lift * (.5 * weight))[:, None] * axis
        if response is not None:
            response.panel(rotation, normal, bone, level)
        rotation[:] = _unit(rotation)


def bake(scene, arms):
    """Bake bone curves in memory, returning the dance_physics per-arm counts."""
    frames = np.arange(scene.frame_start, scene.frame_end + 1, dtype='f')
    report = {}
    fabric = scene.get('dance_version') in (15,16,17)
    tenth = scene.get('dance_version') in (10,11,12,13,14,15,16,17)
    if tenth:
        import cloth_v10
    if fabric:
        import cloth_v15
    check = cloth_v10.CHECK if tenth else CHECK
    if scene.get('dance_version') in (11,12,13,14,15,16,17):
        edition = {11:'第十一版',12:'第十二版',13:'第十三版',14:'第十四版',15:'第十五版',
                   16:'第十六版',17:'第十七版'}[scene['dance_version']]
        check = check.parents[1] / f'渲染检查_{edition}' / '物理测试'
    check.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=check, prefix='solver_') as directory:
        executable = physics._compile(Path(directory), local_temp=tenth)
        for arm in arms:
            started = time.perf_counter()
            names, values = physics._simulate(scene, arm, frames, executable)
            response = (cloth_v15 if fabric else cloth_v10).Hem(scene, arm, frames) if tenth else None
            _skirt(arm, frames, names, values, response)
            if tenth:
                cloth_v10.bow(arm, frames, names, values, scene.render.fps / scene.render.fps_base)
                cloth_v10.finish(names, values, scene.render.fps / scene.render.fps_base)
            if scene.get('dance_version')==9:
                for index,name in enumerate(names):
                    if physics._kind(name)=='skirt':
                        track = values[:,index]
                        flips = np.sum(track[:-1]*track[1:],axis=1)<0
                        track[1:] *= np.cumprod(np.where(flips,-1,1))[:,None]
                        for iteration in range(2):
                            track[1:-1] = _unit(track[:-2]+2*track[1:-1]+track[2:])
            keys = physics._write(arm, frames, names, values)
            report[arm.name] = dict(Counter(map(physics._kind, names)), keys=keys)
            print('Cloth v15' if fabric else 'Cloth v10' if tenth else 'Cloth v3', arm.name, report[arm.name], round(time.perf_counter()-started, 2), 's', flush=True)
    scene.frame_set(scene.frame_current, subframe=scene.frame_subframe)
    return report


def _array(items, prop, width, dtype='f'):
    values = np.empty((len(items), width), dtype=dtype)
    items.foreach_get(prop, values.ravel())
    return values


class Corrector:
    """Frame-independent post-skinning pass in concert's object coordinates."""

    def __init__(self, obj, scene=None):
        mesh = obj.data
        self.arm = obj.find_armature()
        bones = self.arm.data.bones
        self.fitted = 'スカート_0_0' in bones
        self.coat = 'Ctr_L_SkirtA_01' in bones
        rest = _array(mesh.vertices, 'co', 3)
        self.center = np.array(bones['足.L'].head_local, 'f') * np.array([0, 1, 1], 'f')
        self.inverse_bind = bones['下半身'].matrix_local.inverted()
        tris = _array(mesh.loop_triangles, 'vertices', 3, 'i')
        slots = _array(mesh.loop_triangles, 'material_index', 1, 'i').ravel()
        materials = np.array([mat.name.split('.')[0] for mat in mesh.materials])

        def vertices(*labels):
            return np.unique(tris[np.isin(slots, np.flatnonzero(np.isin(materials, labels)))])

        full_waist = self.fitted and scene is not None and scene.get('dance_version') in (10,11,12,13,14,15)
        if self.fitted:
            cloth = vertices('裙', '裙2')
            body = vertices('肌下', '内裤')
            aspect, cutoff, top = .44, .045, .155 if full_waist else .111
        elif self.coat:
            cloth = vertices('衣', '衣2', '衣饰')
            cloth = cloth[np.abs(rest[cloth, 0]) < .216]
            body = vertices('肌', '衣内', '袜')
            aspect, cutoff, top = .76, .038, .157
        else:
            cloth = vertices('体')
            body = vertices('肌下', '裤', '腿环')
            aspect, cutoff, top = .62, .04, .126
        heights = rest[:, 2] - self.center[2]
        self.ids = cloth[heights[cloth] < top]
        self.body = body[(heights[body] < cutoff) & (heights[body] > -.35)]
        self.rest = rest[self.ids] - self.center
        self.blend = _smooth((top - self.rest[:, 2:]) / (top - (.043 if full_waist else .018)))
        horizontal = self.rest[:, :2] * np.array([aspect, 1], 'f')
        self.horizontal = _unit(horizontal)
        count = 48
        angle = np.arctan2(horizontal[:, 1], horizontal[:, 0]) * (count / (2*np.pi))
        self.column = np.floor(angle).astype('i') % count
        self.fraction = (angle-np.floor(angle))[:,None]
        azimuth = np.arange(count, dtype='f')*(2*np.pi/count)
        axes = np.stack([np.cos(azimuth), np.sin(azimuth)], axis=1)
        tilt = np.linspace(-.16, 1.49, 12, dtype='f')
        self.cosine, self.sine = np.cos(tilt), np.sin(tilt)
        self.directions = np.empty((count, len(tilt), 3), 'f')
        self.directions[:, :, :2] = axes[:, None] * self.cosine[None, :, None]
        self.directions[:, :, 2] = self.sine
        self.slope = .82
        self.inverse_speed = 1 / (self.cosine + self.slope*self.sine)
        self.faces = tris[np.isin(tris, self.ids).all(axis=1)]

    def apply(self, coords, graph, normals=None):
        pose = self.arm.evaluated_get(graph).pose.bones
        pelvis = np.asarray(pose['下半身'].matrix @ self.inverse_bind, 'f')
        basis = pelvis[:3, :3]
        origin = pelvis[:3, 3] + basis @ self.center
        shell = (coords[self.ids] - origin) @ basis
        body = (coords[self.body] - origin) @ basis
        support = (self.directions.reshape(-1, 3) @ body.T).max(axis=1).reshape(self.directions.shape[:2])
        upper = np.roll(support, -1, axis=0)
        limits = support[self.column] + self.fraction * (upper - support)[self.column]
        radial = (shell[:, :2] * self.horizontal).sum(axis=1, keepdims=True)
        gaps = (limits + .010 - radial*self.cosine - shell[:, 2:]*self.sine) * self.inverse_speed
        amount = np.maximum(gaps.min(axis=1,keepdims=True),0.) * self.blend
        shell[:, :2] += self.horizontal * amount
        shell[:, 2:] += self.slope * amount
        coords[self.ids] = shell @ basis.T + origin
        if normals is not None:
            points = coords[self.faces]
            area = np.cross(points[:, 1]-points[:, 0], points[:, 2]-points[:, 0])
            sums = np.zeros_like(coords)
            for corner in self.faces.T:
                for axis in range(3):
                    sums[:, axis] += np.bincount(corner, area[:, axis], len(coords))
            valid = self.ids[(sums[self.ids]**2).sum(axis=1) > 1.e-16]
            normals[valid] = _unit(sums[valid])


def install(concert):
    """Call once after importing concert, before the first render()."""
    for performer in concert.cast:
        if hasattr(performer, '_cloth_v3'):
            continue
        performer._cloth_v3 = Corrector(performer.obj, getattr(concert, 'scene', None))

        def update(graph, item=performer):
            obj = item.obj.evaluated_get(graph)
            positions = _array(obj.data.vertices, 'co', 3)
            normals = _array(obj.data.vertices, 'normal', 3)
            item._cloth_v3.apply(positions, graph, normals)
            item.values[:, :3] = positions
            item.values[:, 3:] = normals
            item.buffer.write(item.values)
            item.world = obj.matrix_world.copy()

        performer.update = update
