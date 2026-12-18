import json
import shutil

import numpy as np
from scipy.ndimage import median_filter
from scipy.spatial.transform import Rotation

from dance_track import OUT, FRAMES, blur, norm, unit
from dance_solve import basis, transform, transpose, blend, limit
from dance_v2 import aim, dot
from dance_v4 import TIME, SIDES, window
from dance_v6 import DEST, CAMERA, CAM_TO_WORLD, FOCAL, project
from dance_v9 import Dancer, read, fair, plant, smooth
from verify_reference import joints


destination = OUT/'第十版'
previous = OUT/'第九版'


def envelope(values,radius):
    return radius*np.tanh(values/radius)


def pulse(center,width):
    return np.exp(-((TIME-center)/width)**2)


def arc(center,rise,fall):
    phase = (TIME-center)/np.where(TIME<center,rise,fall)
    return blur(np.maximum(0,1-phase**2),.61)


def accent(matrix,amount):
    soft = smooth(matrix,2.6)
    local = Rotation.from_matrix(transpose(soft[:-1])@soft[1:]).as_rotvec()
    impulse = -blur(np.gradient(np.vstack([local,local[-1]]),axis=0),1.48)
    return soft@Rotation.from_rotvec(envelope(impulse*amount,.095)).as_matrix()


class Performance(Dancer):
    def reference(self,reference,projected,hidden,raw):
        self.raw = raw.before
        self.pixels = reference[::2,:,:2]
        self.trust = blur(np.clip((reference[::2,:,2]-.45)*3,0,1)*(~hidden)[:,None],1.25)
        self.apex = [31.802,31.035,31.497][self.actor]
        self.air = window(self.apex-.24,self.apex+.24,.145)
        self.tuck = pulse(self.apex,.115)*self.air if self.actor==1 else np.zeros(FRAMES)
        self.sync = [101.09,101.07,101.10][self.actor]
        self.small = window(self.sync-.16,self.sync+.16,.13)
        self.active = (1-self.guard)*window(3.6,183.5,.42)
        self.origin = self.tests[self.prefix+'hips'].copy()
        self.depth = ((self.origin*self.scale-CAMERA)@CAM_TO_WORLD[:,2])/FOCAL/self.scale
        miss = projected[::2,:,1]-self.pixels[:,:,1]
        errors = []
        for start in (5,11):
            joint = miss[:,start:start+2].mean(1)
            quality = self.trust[:,start:start+2].min(1)
            valid = (quality>.4)&(abs(joint)<90)
            sample = np.interp(TIME,TIME[valid],joint[valid])
            sample = median_filter(sample,size=3)
            errors.append(blur((sample-blur(sample,12))*quality,1.03)*self.depth)
        self.response = envelope(errors[0]*1.19+errors[1]*.21,.114/self.scale)*self.active
        self.response -= (.014*pulse(self.apex-.267,.081)+.017*pulse(self.apex+.269,.074))/self.scale
        self.response += .018*pulse(self.sync+.02,.085)/self.scale
        self.double = np.minimum(*[self.tests[self.prefix+'clearance'+side] for side in SIDES])*self.scale
        self.origin[:,2] += self.response
        self.shoulder_target = blur(miss[:,5:7].mean(1),1.12)*self.depth
        self.shoulder_target -= blur(self.shoulder_target,12)
        self.shoulder_target *= self.active*self.trust[:,5:7].min(1)
        vertical = self.pixels[:,5:7,1].mean(1)
        rhythm = window(55.35,57.55)+window(67.68,70.04)+window(141.22,143.88)+window(153.92,156.37)
        self.rhythm = rhythm+window(102.31,105.19)+window(174.45,178.91)
        cycle = (blur(vertical,1.01)-blur(vertical,4.7))*self.depth
        self.beat = self.rhythm*envelope(cycle,.072/self.scale)*self.trust[:,5:7].min(1)
        self.origin[:,2] -= .74*self.beat
        self.base_height = self.origin[:,2]-self.response
        self.origin[:,2] += self.air*(self.shoulder_target-self.response)*.9
        self.origin[:,2] -= .018*self.tuck/self.scale
        self.after['下半身'] = self.before['下半身']

    def shoe(self,side,index):
        foot = '足首'+side
        ankle = self.tests[self.prefix+'ankle'+side].copy()
        profile = self.sole*[1-2*index,1,1]-self.head(foot)
        old = self.before[foot]
        clearance = self.tests[self.prefix+'clearance'+side]*self.scale
        lift = np.maximum(0,clearance)
        lift += np.maximum(0,self.double-.009)*self.rhythm*.38
        lift += self.small*([.083,.087,.060][self.actor]*arc(self.sync,.119,.126)-lift)
        flight = arc(self.apex,[.183,.192,.167][self.actor],[.195,.201,.176][self.actor])
        curl = pulse(self.apex+.004,[.119,.122,.133][self.actor])*flight
        target = [.163,.178,.196][self.actor]*flight+[[.182,.145],[.33,.19],[.024,.034]][self.actor][index]*curl
        lift += self.air*(target-lift)
        pitch = np.arctan2(old[:,2,1],old[:,2,2])
        angle = [.48,.56,.21][self.actor]*flight
        roll = (angle-pitch)*self.air+(.18*arc(self.sync,.125,.127)-pitch)*self.small
        rotation = old@Rotation.from_euler('x',roll[:,None]).as_matrix()
        back = [[.201,.159],[.401,.372],[.028,.038]][self.actor][index]
        ankle[:,1] += (self.origin[:,1]+flight*back/self.scale-ankle[:,1])*self.air*flight
        error = self.pixels[:,15+index,0]-project(ankle*self.scale)[:,0]
        ankle[:,0] += blur(error*self.trust[:,15+index],1.1)*self.depth*self.air*flight
        lift += self.air*(fair(lift[:,None],1.8)[:,0].clip(0)-lift)
        ankle[:,1] += .068*self.tuck/self.scale
        if index==0:
            lift += .04*self.tuck
        ankle[:,2] = .00525+lift/self.scale-(rotation[:,2]@profile.T).min(1)
        if self.actor==0 and index==0:
            rotation = blend(rotation,smooth(rotation,135),window(164.93,165.29,.19))
            ankle[:,2] = .00525+lift/self.scale-(rotation[:,2]@profile.T).min(1)
        plant(ankle,rotation,profile,self.scale)
        self.tests[self.prefix+'ankle'+side] = ankle
        self.tests[self.prefix+'clearance'+side] = lift/self.scale
        self.tests[self.prefix+'contact'+side] = lift<.008
        return ankle,rotation

    def flight_height(self,height,ceiling,legs):
        return height

    def legs(self):
        pelvis = self.after['下半身']
        center = (self.head('足.L')+self.head('足.R'))*.5
        pivot = self.head('下半身')
        legs = []
        maximum = []
        for index,side in enumerate(SIDES):
            upper,knee,foot = [label+side for label in ('足','ひざ','足首')]
            thigh = self.head(knee)-self.head(upper)
            shin = self.head(foot)-self.head(knee)
            ankle,rotation = self.shoe(side,index)
            offset = transform(pelvis,self.head(upper)-center)
            width = norm((ankle-self.origin-offset)[:,:2])
            extension = .988+.005*(self.air+self.small)
            reach = np.sqrt(np.maximum(.001,((norm(thigh)+norm(shin))*extension)**2-width**2))
            maximum.append(ankle[:,2]+reach-offset[:,2])
            legs.append((upper,knee,foot,thigh,shin,ankle,rotation,offset))
        ceiling = np.minimum(*maximum)
        height = self.origin[:,2]
        for iteration in range(5):
            height -= blur(np.maximum(height-ceiling,0),.88)*1.26
            bends = []
            for upper,knee,foot,thigh,shin,ankle,rotation,offset in legs:
                vector = ankle-self.origin-offset
                angle = np.arccos(np.clip((norm(vector)**2-norm(thigh)**2-norm(shin)**2)/(2*norm(thigh)*norm(shin)),-1,1))
                filtered = fair(angle[:,None],17)[:,0]
                filtered += .84*self.rhythm*(fair(angle[:,None],2.7)[:,0]-filtered)
                abrupt = np.pad(np.abs(np.diff(angle,n=2)),1)
                strength = np.clip(blur(np.maximum(abrupt-.106,0),.9)*12,0,1)
                filtered += strength*(fair(angle[:,None],11)[:,0]-filtered)
                bends.append((angle-filtered)*norm(thigh)*norm(shin)*np.sin(angle)/np.maximum(.3,-vector[:,2]))
            height += .6*np.minimum(*bends)+.25*np.maximum(*bends)
        height[:] = self.flight_height(height,ceiling,legs)
        height -= .0018*np.logaddexp(0,(height-ceiling)/.0018)
        height += (self.tests[self.prefix+'hips'][:,2]-height)*self.guard
        self.tests[self.prefix+'hips'] = self.origin
        self.motion[self.prefix+'root/p'] = self.origin-pivot-transform(pelvis,center-pivot)
        for upper,knee,foot,thigh,shin,ankle,rotation,offset in legs:
            first = transform(self.before[upper],thigh)
            second = transform(self.before[knee],shin)
            guide = unit(first+second)
            pole = unit(first-guide*dot(first,guide)[:,None])
            vector = ankle-self.origin-offset
            frame = basis(vector,blur(pole,.64))
            length = norm(vector)
            along = (length**2+norm(thigh)**2-norm(shin)**2)/(2*length)
            angle = np.arccos((along/norm(thigh)).clip(-1,1))
            back = np.arccos(((length-along)/norm(shin)).clip(-1,1))
            for bone,parent,rest,turn in [(upper,'下半身',thigh,angle),(knee,upper,shin,-back)]:
                target = frame@Rotation.from_euler('z',turn[:,None]).as_matrix()@basis(rest,[0,-1,0]).T
                self.write(bone,target,parent,False)
            self.write(foot,rotation,knee,False)

    def upper(self):
        guard = [window(75.55,76.55)+window(85.38,86.11),window(31.8,32.56)+window(32.95,33.7),window(162.62,163.25)][self.actor]
        self.free = self.active*(1-guard)*(1-window(22.81,24.1))*(1-window(79.86,80.61))
        dip = pulse(self.apex-.252,.092)+pulse(self.apex+.262,.098)
        rise = pulse(self.apex,.136)
        spine = np.column_stack([.074*dip-.047*rise,np.zeros(FRAMES),np.zeros(FRAMES)])
        for bone,parent,amount in [('上半身',None,.54),('上半身1','上半身',.82),('上半身2','上半身1',1)]:
            matrix = accent(self.raw[bone],1.9)@Rotation.from_rotvec(spine*amount).as_matrix()
            self.write(bone,blend(self.before[bone],matrix,.76*self.free),parent)
        face = accent(self.raw['頭'],2.1)
        relative = transpose(self.before['上半身2'])@face
        nod = Rotation.from_matrix(relative).as_rotvec()
        nod[:,1] += .12*np.tanh(nod[:,1]*3.3)
        nod[:,0] += .033*(dip-rise)
        target = self.before['上半身2']@limit(Rotation.from_rotvec(nod).as_matrix(),1.4)
        head = blend(self.before['頭'],target,self.active*.83)
        self.write('首',blend(self.after['上半身2'],head,.48),'上半身2')
        self.write('頭',head,'首')

    def arm(self,index,side):
        shoulder,upper,elbow,twist,wrist = [label+side for label in ('肩','腕','ひじ','手捩','手首')]
        for key,parent,strength in [(shoulder,'上半身2',2.1),(upper,shoulder,1.8),(elbow,upper,1.8),(twist,elbow,1.65),(wrist,twist,1.5)]:
            pose = blend(self.before[key],accent(self.raw[key],strength),self.free*.89)
            if key==shoulder:
                shoulder_line = self.pixels[:,5]-self.pixels[:,6]
                tilt = np.arctan2(shoulder_line[:,1],np.maximum(abs(shoulder_line[:,0]),50))
                wave = blur(tilt,1.3)-blur(tilt,5)
                residual = self.shoulder_target-(self.origin[:,2]-self.base_height)-.52*self.beat
                width = norm(self.head(upper)-self.head(shoulder))
                offset = blur(envelope(blur(residual,1.13)/width,.22),1.01)
                bank = envelope(wave,.19)*.42-(1-2*index)*offset
                pose = pose@Rotation.from_euler('y',(bank*self.free)[:,None]).as_matrix()
            self.write(key,pose,parent)
        root = self.motion[self.prefix+'root/p']+self.head('上半身')
        for bone,child in [('上半身','上半身1'),('上半身1','上半身2'),('上半身2',shoulder),(shoulder,upper)]:
            root += transform(self.after[bone],self.head(child)-self.head(bone))
        first = transform(self.after[upper],self.head(elbow)-self.head(upper))
        second = transform(self.after[elbow],self.head(wrist)-self.head(elbow))
        position = root+first+second
        error = self.pixels[:,9+index]-project(position*self.scale)
        quality = self.trust[:,9+index]/(1+(norm(error)/64)**4)
        delta = blur(error*quality[:,None],.93)*self.depth[:,None]
        change = np.column_stack([delta,np.zeros(FRAMES)])@CAM_TO_WORLD.T
        correction = smooth(limit(aim(unit(first+second),unit(first+second+change)),.17),9)
        correction = blend(np.broadcast_to(np.eye(3),correction.shape),correction,.85*self.free)
        for bone,parent in [(upper,shoulder),(elbow,upper),(twist,elbow),(wrist,twist)]:
            self.write(bone,correction@self.after[bone],parent,False)


def main():
    destination.mkdir(exist_ok=True)
    rigs = json.loads((OUT/'dance_rig.json').read_text(encoding='utf8'))
    projected = joints('第九版',rigs)
    reference = np.load(DEST/'rtmpose60.npy').astype(float)
    hidden = np.repeat(np.load(OUT/'dance_tracks.npz')['interpolated'],3,axis=1)[:,:FRAMES]
    motion = read(previous/'dance_motion.npz')
    tests = read(previous/'dance_targets.npz')
    raw = read(OUT/'第八版'/'dance_motion.npz')
    for actor,(name,rig) in enumerate(rigs.items()):
        performer = Performance(name,rig,actor,motion,tests)
        performer.reference(reference[:,actor],projected[:,actor],hidden[actor],Dancer(name,rig,actor,raw,tests))
        performer.legs()
        performer.upper()
        for index,side in enumerate(SIDES):
            performer.arm(index,side)
    for key,values in motion.items():
        assert np.isfinite(values).all(),key
        if key.endswith('/q'):
            assert np.min(dot(values[:-1],values[1:]))>0,key
    np.savez_compressed(destination/'dance_motion.npz',**{key:values.astype('f') for key,values in motion.items()})
    np.savez_compressed(destination/'dance_targets.npz',**tests)
    for filename in ('reactions.npz','stage.json'):
        shutil.copyfile(previous/filename,destination/filename)


if __name__=='__main__':
    main()
