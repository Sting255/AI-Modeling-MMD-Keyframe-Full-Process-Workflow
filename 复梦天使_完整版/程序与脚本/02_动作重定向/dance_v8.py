import json

import numpy as np
from scipy.spatial.transform import Rotation
from scipy.ndimage import maximum_filter1d

from dance_track import OUT, blur, unit, norm
from dance_v4 import TIME, window
from dance_v6 import main, CONTACTS
from dance_v7 import Performance
from dance_solve import transform, transpose, quaternion
from dance_v2 import aim


class Continuity(Performance):
    def landing(self,clearances,ankles):
        spans = [(13.7,15.3),(36.4,38),(43.2,49.3),(96.4,97.6),(109.7,111.2),
                 (114.7,117.6),(119,121.3),(132.1,134.5),(164.5,166.2)]
        self.lock = sum(window(start,stop,.24) for start,stop in spans)
        return super().landing(clearances,ankles)

    def occlusion_keys(self,key,values):
        values = super().occlusion_keys(key,values)
        if not key.startswith(('腕.', 'ひじ.', '手首.', '手捩.')):
            return values
        suffix = key.split('/')[0][-2:]
        pair = self.actor if suffix=='.L' else self.actor-1
        protect = 0
        if 0<=pair<2:
            protect = sum(window(start-.04,stop+.04,.18) for start,stop in CONTACTS[pair])
        upper,lower,_ = self.segments(suffix)
        wrist = self.start(suffix)+transform(self.world['腕'+suffix],upper)+transform(self.world['ひじ'+suffix],lower)
        change = np.pad(norm(np.diff(wrist,n=2,axis=0)),1)
        strength = np.clip((change-.031)/.023,0,1)
        if key.startswith('手'):
            curvature = np.pad(norm(np.diff(values,n=2,axis=0)),1)
            strength = np.maximum(strength*.36,np.clip((curvature-.022)/.024,0,1))
        weight = blur(maximum_filter1d(strength,7),1.75)*(1-protect)
        result = unit(values+(blur(values,1.45)-values)*weight[:,None])
        if self.actor==0 and suffix=='.R':
            result = unit(result+(blur(result,1.48)-result)*window(47.77,48.06,.19)[:,None])
        return result


def separate(folder):
    with np.load(folder/'dance_motion.npz') as archive:
        motion = dict(archive)
    rigs = json.loads((OUT/'dance_rig.json').read_text(encoding='utf8'))
    for actor,(name,rig) in enumerate(rigs.items()):
        bones = {key:np.array(value) for key,value in rig['bones'].items()}
        for side,suffix in enumerate(('.L','.R')):
            world = np.eye(3)
            for bone in ['上半身','上半身1','上半身2','肩'+suffix,'腕'+suffix]:
                basis = bones[bone][:3,:3]
                key = name+'/'+bone+'/q'
                rotation = Rotation.from_quat(motion[key][:,[1,2,3,0]]).as_matrix()
                parent = world
                world = parent@basis@rotation@basis.T
            delta = np.zeros((len(TIME),3))
            if actor==0:
                active = window(75.31,76.65,.22)+window(85.24,86.13,.22)
                delta[:,0] = (1-2*side)*.067*active
                delta[:,1] = -.016*active
            elif actor==1:
                active = window(31.73,32.56,.17)+window(32.95,33.68,.17)
                delta[:,1] = (-.081,.047)[side]*active
                delta[:,2] = (.025,-.057)[side]*active
                delta[:,0] = (-.025,.044)[side]*window(33.24,33.73,.19)
                delta[:,2] += (.025,-.032)[side]*window(33.27,33.73,.2)
            else:
                active = window(162.8,163.07,.17)
                delta[:,0] = (.114,-.121)[side]*active
                delta[:,1] = (.013,-.011)[side]*active
                delta[:,2] = (-.057,.063)[side]*active
            previous = bone
            current = world
            direction = np.zeros_like(delta)
            for child in ['ひじ'+suffix,'手捩'+suffix,'手首'+suffix,'中指１'+suffix]:
                direction += transform(current,bones[child][:3,3]-bones[previous][:3,3])
                rest = bones[child][:3,:3]
                local = Rotation.from_quat(motion[name+'/'+child+'/q'][:,[1,2,3,0]]).as_matrix()
                current = current@rest@local@rest.T
                previous = child
            target = aim(unit(direction),unit(direction+delta))@world
            corrected = quaternion(basis.T@transpose(parent)@target@basis)
            corrected *= np.sign(np.sum(motion[key]*corrected,axis=1,keepdims=True))
            active = norm(delta)>0
            motion[key][active] = corrected[active]
    np.savez_compressed(folder/'dance_motion.npz',**motion)


if __name__=='__main__':
    main(Continuity,OUT/'第八版')
    separate(OUT/'第八版')
