import bpy
import numpy as np

import dance_physics as physics
import native_cloth
from native_cloth import _smooth, _unit, peak_excess
from native_physics import Motion
from soft_trial import Trial, bake, tree


def damp_upper(arm, frames):
    channels = physics._channels(arm)
    for name in ('上半身1', '上半身2', '肩.L', '肩.R'):
        bone = arm.pose.bones[name]
        curves = channels[bone.path_from_id('rotation_quaternion')]
        values = physics._sample(curves, bone.rotation_quaternion, frames)
        signs = np.where((values[1:]*values[:-1]).sum(1)<0, -1, 1)
        values[1:] *= np.cumprod(signs)[:, None]
        padded = np.pad(values, ((4,0),(0,0)), mode='edge')
        target = sum(weight*padded[4-delay:4-delay+len(values)]
                     for delay,weight in enumerate((.38,.29,.19,.10,.04)))
        delta = target-values
        bound = .007 if name.startswith('肩') else .0035
        result = values+delta*(bound/np.sqrt(bound**2+(delta**2).sum(1,keepdims=True)))
        result /= np.linalg.norm(result,axis=1,keepdims=True)
        for axis,curve in curves.items():
            keys = curve.keyframe_points
            keys.clear()
            keys.add(len(frames))
            keys.foreach_set('co',np.column_stack([frames,result[:,axis]]).astype('f').ravel())
            keys.foreach_set('interpolation',np.full(len(frames),bpy.types.Keyframe.bl_rna.properties['interpolation'].enum_items['LINEAR'].value,'i'))
            curve.update()
    arm.animation_data.action.update_tag()
    arm.update_tag()


def simulate_band(motion):
    angle = np.arange(16)*np.pi/8
    ring = np.stack([.15*np.cos(angle),.11*np.sin(angle),np.full(16,-.12)],axis=1)
    orientation = motion.transform('下半身')[0]
    anchors = ring @ orientation.transpose(0,2,1)+motion.point('下半身')[:,None]
    filtered = np.pad(anchors, ((3,3),(0,0),(0,0)),mode='edge')
    for iteration in range(3):
        filtered = .25*(filtered[:-2]+2*filtered[1:-1]+filtered[2:])
    forces = -3600*np.gradient(np.gradient(filtered,axis=0),axis=0)
    forces = 16*np.tanh(forces/16)
    positions = np.zeros_like(forces)
    velocity = np.zeros_like(ring)
    offset = np.zeros_like(ring)
    neighbors = (np.arange(16)[:,None]+[-1,1])%16
    for frame in range(1,len(forces)):
        for step in range(4):
            force = forces[frame-1]+(forces[frame]-forces[frame-1])*((step+1)/4)
            tension = offset[neighbors[:,0]]+offset[neighbors[:,1]]-2*offset
            velocity += (.45*force+490*tension-330*offset-19*velocity)/240
            offset += velocity/240
        positions[frame] = .015*np.tanh(offset/.015)
    return (positions @ motion.cache[None][0]).astype('f')


class Drape(Trial):
    def __init__(self,obj):
        super().__init__(obj)
        phase = np.arctan2(self.waist[:,1], self.waist[:,0])*8/np.pi
        self.left = np.floor(phase).astype(int)%16
        self.blend_ring = (phase-np.floor(phase))[:,None]
        self.free = _smooth((.05-self.waist[:,2:])/.185)
        if self.fitted:
            lateral,depth,height = self.waist.T
            mask = (_smooth((-depth-.015)/.052)*_smooth((.165-abs(lateral))/.065)*
                    _smooth((height+.135)/.083)*_smooth((.113-height)/.053))
            self.front = np.flatnonzero(mask>.0001)
            self.fade = mask[self.front,None]
            samples = self.waist[self.front]
            centers = np.unique(np.round(samples/.012),axis=0)*.012
            distance = (samples[:,None]-centers)*[1.,.32,1.]
            kernel = np.exp(-(distance**2).sum(2)/.00062).astype('f')
            self.scatter = (kernel/kernel.sum(0)).T.copy()
            self.gather = kernel/kernel.sum(1,keepdims=True)

    def apply(self,coords,graph,normals=None):
        raw = coords[self.hem.ids]
        super().apply(coords,graph,normals)
        if self.priming:
            return
        panel = self.hem
        base = coords[panel.ids]
        obstacles = [body.tree(coords) for body in self.obstacles]
        original = tree(panel,base)
        limits = [len(original.overlap(body)) for body in obstacles]
        folds = len(self.self_contact.contacts(base))
        maximum = peak_excess(panel,base)+.00045
        current = base
        if self.fitted:
            delta = (base-raw)[self.front]
            shared = self.gather @ (self.scatter @ delta)
            direction = (self.pelvis @ np.array([0.,-1.,.22],'f'))
            for lift in (.002,.006,.011,.016):
                candidate = base.copy()
                candidate[self.front] += self.fade*(shared-delta+lift*direction)
                if peak_excess(panel,candidate)>maximum:
                    continue
                remaining = len(self.self_contact.contacts(candidate))
                if remaining>folds:
                    continue
                surface = tree(panel,candidate)
                counts = [len(surface.overlap(body)) for body in obstacles]
                if all(count<=cap for count,cap in zip(counts,limits)):
                    current,folds,limits = candidate,remaining,counts
                    break
        ring = self.band[int(self.last)-1]
        shift = ring[self.left]*(1-self.blend_ring)+ring[(self.left+1)%16]*self.blend_ring
        outward = self.radial @ self.pelvis.T
        move = self.free*(shift+.55*outward*np.linalg.norm(shift,axis=1,keepdims=True))
        for gain in (1.,.5,.25):
            candidate = current+gain*move
            if peak_excess(panel,candidate)>maximum:
                continue
            if len(self.self_contact.contacts(candidate))>folds:
                continue
            surface = tree(panel,candidate)
            if all(len(surface.overlap(body))<=cap for body,cap in zip(obstacles,limits)):
                current = candidate
                break
        if current is not base:
            panel.write(current,coords,normals)
        if self.fitted and self.refit:
            bones = self.arm.evaluated_get(graph).pose.bones
            axis = _unit(np.array(bones['手首.L'].head-bones['ひじ.L'].head,'f'))
            sleeve = self.cuffs[0]
            weight = _smooth((self.cuff_rest[0][:,0:1]-.345)/.135)
            sleeve.write(coords[sleeve.ids]-.036*weight*axis,coords,normals)


def install(concert):
    native_cloth.Corrector = Drape
    native_cloth.install(concert)
    frames = np.arange(1,concert.scene.frame_end+1)
    for performer in concert.cast:
        solver = performer._cloth_v3
        solver.refit = '--refit-cuff' in concert.args
        damp_upper(solver.arm,frames)
        solver.drift = bake(performer.obj,frames)
        solver.band = simulate_band(Motion(solver.arm,frames))
