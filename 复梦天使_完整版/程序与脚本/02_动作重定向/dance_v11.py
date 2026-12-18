import json
import shutil

import numpy as np
from scipy.spatial.transform import Rotation

from dance_track import OUT, FRAMES, blur, norm, unit, expand, fill, median
from dance_solve import transform, quaternion, blend
from dance_v2 import reads, dot
from dance_v4 import SIDES, window
from dance_v6 import DEST, CAM_TO_WORLD, project
from dance_v9 import Dancer, read, fair, plant
from dance_v10 import Performance, envelope, pulse
from verify_reference import joints


destination = OUT/'第十一版'


class Concert(Performance):
    def shoe(self,side,index):
        ankle,rotation = super().shoe(side,index)
        if self.actor==1 and index==0:
            lift = self.tests[self.prefix+'clearance.L']
            soften = (blur(lift,1.32)-lift)*pulse(143.63,.106)
            lift += soften
            ankle[:,2] += soften
            self.tests[self.prefix+'contact.L'] = lift*self.scale<.008
        if self.actor==0 and index==0:
            turn = window(165.04,165.46,.23)
            rotation = rotation@Rotation.from_euler('x',(.074*turn)[:,None]).as_matrix()
            profile = self.sole-self.head('足首.L')
            ankle[:,2] = .00525+self.tests[self.prefix+'clearance.L']-(rotation[:,2]@profile.T).min(1)
            plant(ankle,rotation,profile,self.scale)
        return ankle,rotation

    def look(self):
        eyes = self.pixels[:,1]-self.pixels[:,2]
        ears = self.pixels[:,3]-self.pixels[:,4]
        span = norm(ears).clip(30)
        confidence = self.trust[:,0:5].min(1)*np.clip((eyes[:,0]-8)/10,0,1)
        head = self.after['頭']
        incline = np.arctan2(eyes[:,1],eyes[:,0].clip(12))
        pitch = (self.pixels[:,0,1]-self.pixels[:,3:5,1].mean(1))/span
        roll_error = incline-np.arctan2(-head[:,2,0],head[:,0,0].clip(.3))
        pitch_error = (pitch-.045)*1.27-np.arcsin(head[:,2,1].clip(-1,1))
        angles = np.column_stack([envelope(pitch_error,.32),envelope(roll_error,.24)])
        adjustment = blur(median(angles,3)*confidence[:,None],1.48)
        adjustment[:,0] -= .14*window(141.59,143.85,.18)+.074*pulse(self.apex,.18)
        adjustment *= self.active[:,None]
        target = head@Rotation.from_euler('xy',adjustment).as_matrix()
        self.write('首',blend(self.after['上半身2'],target,.46),'上半身2')
        self.write('頭',target,'首')

    def reach(self,index,side):
        shoulder,upper,elbow,twist,wrist = [part+side for part in ('肩','腕','ひじ','手捩','手首')]
        start = self.motion[self.prefix+'root/p']+self.head('上半身')
        for parent,child in [('上半身','上半身1'),('上半身1','上半身2'),('上半身2',shoulder)]:
            start += transform(self.after[parent],self.head(child)-self.head(parent))
        vectors = [transform(self.after[parent],self.head(child)-self.head(parent))
                   for parent,child in [(shoulder,upper),(upper,elbow),(elbow,wrist)]]
        points = start[:,None]+np.cumsum(np.stack(vectors,1),axis=1)
        errors = self.pixels[:,5+index:11:2]-project(points*self.scale)
        errors[:,0] -= blur(median(errors[:,0],3),8)
        confidence = self.trust[:,5+index:11:2]/(1+(norm(errors)/getattr(self,'reach_radius',47))**4)
        offsets = blur(median(errors,3)*confidence[:,:,None],.78)*self.depth[:,None,None]
        jacobian = np.zeros((FRAMES,6,9))
        for joint,vector in enumerate(vectors):
            derivatives = np.cross(vector[:,None],CAM_TO_WORLD.T[None,:2])
            for endpoint in range(joint,3):
                jacobian[:,2*endpoint:2*endpoint+2,3*joint:3*joint+3] = derivatives
        penalty = np.repeat([.041,.071,.067],3)/self.scale
        jacobian /= penalty
        weights = np.repeat([1.4,1.,1.65],2)[None,:,None]
        system = jacobian*weights
        solution = np.linalg.solve(system@system.transpose(0,2,1)+np.eye(6),offsets.reshape(-1,6,1)*weights)
        delta = (system.transpose(0,2,1)@solution)[:,:,0]/penalty
        delta = fair(envelope(delta,np.repeat([.18,.12,.12],3)),getattr(self,'reach_filter',9))*self.free[:,None]
        rotations = [Rotation.from_rotvec(track).as_matrix() for track in np.split(delta,3,axis=1)]
        for bone,parent,change in [(shoulder,'上半身2',0),(upper,shoulder,1),(elbow,upper,2),(twist,elbow,2),(wrist,twist,2)]:
            self.write(bone,rotations[change]@self.after[bone],parent,False)
        for bone in (shoulder,upper,elbow,twist,wrist):
            key = self.prefix+bone+'/q'
            values = self.motion[key]
            rotation = Rotation.from_quat(values[:,[1,2,3,0]])
            speed = (rotation[:-1].inv()*rotation[1:]).as_rotvec()
            abrupt = np.pad(norm(np.diff(speed,axis=0)),1)
            influence = blur(np.clip((abrupt-.059)*25,0,1),1.1)*self.free
            self.motion[key] = unit(values+(fair(values,getattr(self,'arm_filter',6))-values)*influence[:,None])

    def fingers(self,index,side,points,valid):
        reliability = expand(valid.astype(float),1.1)
        protected = window(22.7,24.22)+window(79.7,80.8)
        weight = reliability*self.free*(1-protected)
        for digit,finger in enumerate('人中薬小',1):
            base = 3+digit*4
            proximal = unit(points[:,base-1]-points[:,base])
            distal = unit(points[:,base-3]-points[:,base-2])
            angle = np.arccos(dot(proximal,distal).clip(-1,1))
            curve = expand(fill(angle,~valid),1.24)
            attack = envelope(curve-blur(curve,5),.52)
            for segment,number in enumerate('１２３'):
                key = self.prefix+finger+'指'+number+side+'/q'
                local = Rotation.from_quat(self.motion[key][:,[1,2,3,0]]).as_rotvec()
                length = norm(local)
                change = attack*[.26,.44,.25][segment]+.13*(length-blur(length,5))
                change -= (.13*segment+.06*digit)*np.gradient(length)
                amount = np.clip(length+change,.024,[1.31,1.57,1.02][segment])-length
                adjusted = local+unit(local)*(weight*amount)[:,None]
                self.motion[key] = quaternion(Rotation.from_rotvec(adjusted).as_matrix())


def build(solver,destination,refine=None):
    destination.mkdir(exist_ok=True)
    rigs = json.loads((OUT/'dance_rig.json').read_text('utf8'))
    projected = joints('第九版',rigs)
    reference = np.load(DEST/'rtmpose60.npy').astype(float)
    tracks,hands,valid,_ = reads()
    hidden = np.repeat(tracks['interpolated'],3,axis=1)[:,:FRAMES]
    motion = read(OUT/'第九版'/'dance_motion.npz')
    tests = read(OUT/'第九版'/'dance_targets.npz')
    raw = read(OUT/'第八版'/'dance_motion.npz')
    for actor,(name,rig) in enumerate(rigs.items()):
        performer = solver(name,rig,actor,motion,tests)
        performer.reference(reference[:,actor],projected[:,actor],hidden[actor],Dancer(name,rig,actor,raw,tests))
        if actor==1:
            performer.origin[:,2] -= .013*pulse(143.62,.085)
        performer.legs()
        performer.upper()
        performer.look()
        for index,side in enumerate(SIDES):
            performer.arm(index,side)
            performer.reach(index,side)
            performer.fingers(index,side,hands[:,actor,index],valid[:,actor,index])
            if refine is not None:
                refine(performer,index,side)
    for key,values in motion.items():
        assert np.isfinite(values).all(),key
        if key.endswith('/q'):
            assert np.min(dot(values[:-1],values[1:]))>0,key
    np.savez_compressed(destination/'dance_motion.npz',**{key:values.astype('f') for key,values in motion.items()})
    np.savez_compressed(destination/'dance_targets.npz',**tests)
    for filename in ('reactions.npz','stage.json'):
        shutil.copyfile(OUT/'第十版'/filename,destination/filename)


if __name__=='__main__':
    build(Concert,destination)
