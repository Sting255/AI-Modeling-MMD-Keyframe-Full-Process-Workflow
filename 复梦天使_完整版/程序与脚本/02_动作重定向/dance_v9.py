import json
import shutil

import numpy as np
from scipy.linalg import solveh_banded
from scipy.ndimage import maximum_filter1d
from scipy.spatial.transform import Rotation

from dance_track import OUT, FRAMES, blur, norm, unit
from dance_solve import basis, transform, transpose, quaternion, blend
from dance_v2 import dot
from dance_v4 import TIME, SIDES, window


source = OUT/'第八版'
destination = OUT/'第九版'


def fair(values, strength, weights=None):
    count = len(values)
    weights = np.ones(count) if weights is None else weights
    bands = np.zeros((4,count))
    bands[0] = weights
    for coeff, penalty in [([1,-2,1],.18*strength),([-1,3,-3,1],strength)]:
        width = count-len(coeff)+1
        for offset, first in enumerate(coeff):
            for index in range(offset,len(coeff)):
                bands[index-offset,offset:offset+width] += first*coeff[index]*penalty
    return solveh_banded(bands,weights[:,None]*values,lower=True)


def smooth(matrix,strength):
    values = unit(fair(quaternion(matrix),strength))
    return Rotation.from_quat(values[:,[1,2,3,0]]).as_matrix()


def shift(matrix,frames):
    speed = Rotation.from_matrix(transpose(matrix[:-1])@matrix[1:]).as_rotvec()
    return matrix@Rotation.from_rotvec(blur(np.vstack([speed,speed[-1]]),1.7)*frames).as_matrix()


def plant(ankle,rotation,profile,scale):
    from verify_v3 import interpolate
    dense = interpolate(quaternion(rotation),True)
    world = Rotation.from_quat(dense[:,[1,2,3,0]]).as_matrix()
    points = profile@transpose(world)+interpolate(ankle,True)[:,None]
    heights = points[:,:,2]
    indices = np.maximum(heights[:-1],heights[1:]).argmin(1)
    frames = np.arange(len(indices))
    height = np.maximum(heights[frames,indices],heights[frames+1,indices])
    delta = points[frames+1,indices,:2]-points[frames,indices,:2]
    correction = np.zeros_like(ankle[:,:2])
    for iteration in range(8):
        velocity = delta+np.diff(interpolate(correction,True),axis=0)
        excess = np.maximum(norm(velocity)-.209/(60*scale),0)
        excess *= np.clip((.019-height)/.0018,0,1)
        adjustment = -unit(velocity)*excess[:,None]
        path = np.vstack([np.zeros(2),adjustment[:-1].reshape(-1,2,2).sum(1).cumsum(0)])
        correction += blur(path-blur(path,10),.62)
    ankle[:,:2] += correction


def read(path):
    with np.load(path) as data:
        return {key:value.astype(float) for key,value in data.items()}


class Dancer:
    def __init__(self,name,rig,actor,motion,tests):
        self.prefix = name+'/'
        self.actor = actor
        self.bones = {key:np.asarray(value) for key,value in rig['bones'].items()}
        self.sole = np.asarray(rig['sole'])
        self.motion = motion
        self.tests = tests
        self.before = {}
        self.after = {}
        self.guard = window(34.13,36.63,.31)+window(183.32,190.85,.34)
        self.gain = [1.04,.89,1.12][actor]
        self.scale = [.994,1.282,1.201][actor]
        for chain in [['下半身'],['上半身','上半身1','上半身2','首','頭']]:
            self.chain(chain,None)
        for side in SIDES:
            self.chain([label+side for label in ('足','ひざ','足首')],'下半身')
            self.chain([label+side for label in ('肩','腕','ひじ','手捩','手首')],'上半身2')

    def head(self,key):
        return self.bones[key][:3,3]

    def chain(self,chain,parent):
        world = self.before.get(parent,np.eye(3))
        for key in chain:
            rest = self.bones[key][:3,:3]
            local = Rotation.from_quat(self.motion[self.prefix+key+'/q'][:,[1,2,3,0]]).as_matrix()
            world = world@rest@local@rest.T
            self.before[key] = world

    def write(self,key,matrix,parent=None,guard=True):
        if guard:
            matrix = blend(matrix,self.before[key],self.guard)
        rest = self.bones[key][:3,:3]
        relative = matrix if parent is None else transpose(self.after[parent])@matrix
        self.motion[self.prefix+key+'/q'] = quaternion(rest.T@relative@rest)
        self.after[key] = matrix

    def stance(self):
        hips = self.tests[self.prefix+'hips']
        feet = []
        support = []
        ceilings = []
        center = (self.head('足.L')+self.head('足.R'))*.5
        pelvis = smooth(self.before['下半身'],15)
        travel = blur(np.gradient(hips,axis=0),2.4)*30*self.scale
        local = transform(transpose(pelvis),travel)
        for side in SIDES:
            lift = self.tests[self.prefix+'clearance'+side]*self.scale
            support.append(np.exp(-np.maximum(lift,0)*48))
        balance = blur(support[0]-support[1],2.4)
        roll = .034*balance+.021*np.tanh(local[:,0])
        tilt = np.column_stack([-.016*np.tanh(local[:,1]),roll,.018*np.tanh(local[:,0])])
        self.write('下半身',pelvis@Rotation.from_rotvec(tilt*self.gain).as_matrix())
        pelvis = self.after['下半身']
        origin = fair(hips,22)
        origin += pelvis[:,:,0]*(.011*balance/self.scale)[:,None]
        origin += (hips-origin)*self.guard[:,None]
        self.travel = travel
        self.balance = balance
        for index,side in enumerate(SIDES):
            upper,knee,foot = [label+side for label in ('足','ひざ','足首')]
            offset = transform(pelvis,self.head(upper)-center)
            ankle = self.tests[self.prefix+'ankle'+side].copy()
            profile = self.sole*[1-2*index,1,1]-self.head(foot)
            old = self.before[foot]
            free = blur(np.clip((1-support[index]-.48)*2,0,1),1.2)
            rotation = blend(old,smooth(old,12),free)
            if self.actor==1 and side=='.R':
                rotation = blend(rotation,smooth(old,80),window(46.4,46.82,.25))
            if self.actor==0 and side=='.L':
                rotation = blend(rotation,smooth(old,80),window(160.25,160.55,.25)+window(165.1,165.4,.25))
            height = ankle[:,2]+(old[:,2]@profile.T).min(1)
            smoothed = fair(ankle,25,1+550*support[index]**6)
            ankle[:,:2] = smoothed[:,:2]
            ground = fair(height[:,None],10,1+48*support[index]**2)[:,0]
            ground = .0051+.00035*np.logaddexp(0,(ground-.0051)/.00035)
            ankle[:,2] = ground-(rotation[:,2]@profile.T).min(1)
            ankle[:,2] = np.maximum(fair(ankle[:,2:],7,1+42*support[index]**2)[:,0],ankle[:,2]-.0012)
            plant(ankle,rotation,profile,self.scale)
            thigh = self.head(knee)-self.head(upper)
            shin = self.head(foot)-self.head(knee)
            distance = norm(ankle[:,:2]-origin[:,:2]-offset[:,:2])
            reach = np.sqrt(np.maximum(.001,((norm(thigh)+norm(shin))*.985)**2-distance**2))
            ceilings.append(ankle[:,2]+reach-offset[:,2])
            feet.append((upper,knee,foot,thigh,shin,ankle,rotation,offset))
        ceiling = np.minimum(*ceilings)
        height = origin[:,2].copy()
        for iteration in range(4):
            excess = np.maximum(height-ceiling,0)
            height -= blur(maximum_filter1d(excess,3),1.2)*1.17
        for iteration in range(6):
            adjustments = []
            for upper,knee,foot,thigh,shin,ankle,rotation,offset in feet:
                vector = ankle-origin-offset
                vector[:,2] += origin[:,2]-height
                reach = norm(vector)
                angle = np.arccos(np.clip((reach**2-norm(thigh)**2-norm(shin)**2)/(2*norm(thigh)*norm(shin)),-1,1))
                target = fair(angle[:,None],42)[:,0]
                adjustments.append((angle-target)*norm(thigh)*norm(shin)*np.sin(angle)/np.maximum(.3,-vector[:,2]))
            height += .57*np.minimum(*adjustments)+.19*np.maximum(*adjustments)
            height = fair(height[:,None],2.4)[:,0]
            height -= blur(maximum_filter1d(np.maximum(height-ceiling,0),3),1.05)
        origin[:,2] = height+(hips[:,2]-height)*self.guard
        pivot = self.head('下半身')
        self.motion[self.prefix+'root/p'] = origin-pivot-transform(pelvis,center-pivot)
        self.tests[self.prefix+'hips'] = origin
        for upper,knee,foot,thigh,shin,ankle,rotation,offset in feet:
            vector = ankle-origin-offset
            length = norm(vector)
            axis = unit(vector)
            first = transform(self.before[upper],thigh)
            second = transform(self.before[knee],shin)
            guide = unit(first+second)
            pole = unit(first-guide*dot(first,guide)[:,None])
            frame = basis(axis,blur(pole,1.65))
            along = (length**2+norm(thigh)**2-norm(shin)**2)/(2*length)
            angle = np.arccos((along/norm(thigh)).clip(-1,1))
            back = np.arccos(((length-along)/norm(shin)).clip(-1,1))
            for bone,parent,rest,turn in [(upper,'下半身',thigh,angle),(knee,upper,shin,-back)]:
                target = frame@Rotation.from_euler('z',turn[:,None]).as_matrix()@basis(rest,[0,-1,0]).T
                self.write(bone,target,parent,False)
            self.write(foot,rotation,knee,False)
            self.tests[self.prefix+'ankle'+foot[-2:]] = ankle
            self.tests[self.prefix+'clearance'+foot[-2:]] = ankle[:,2]+(rotation[:,2]@profile_for(self,foot).T).min(1)-.00525
            self.tests[self.prefix+'contact'+foot[-2:]] = self.tests[self.prefix+'clearance'+foot[-2:]]<.008

    def torso(self):
        chest = smooth(self.before['上半身2'],24)
        acceleration = blur(np.gradient(self.travel,axis=0)*30,2.35)
        lean = transform(transpose(chest),acceleration)
        roll = .041*np.tanh(lean[:,0]/4.5)-.031*self.balance
        pitch = -.044*np.tanh(lean[:,1]/4.2)+.019*np.tanh(lean[:,2]/4.5)
        turn = np.zeros(FRAMES)
        for side,sign in zip(SIDES,[1,-1]):
            extension = transform(self.before['腕'+side],self.head('ひじ'+side)-self.head('腕'+side))
            turn += sign*transform(transpose(chest),extension)[:,1]*self.scale
        lead = blur(turn,2.1)-blur(turn,8)
        twist = -.063*np.tanh(lead*6.3)
        gesture = window(22.85,24.09,.31)+window(79.9,80.59,.23)
        self.gesture = gesture
        flow = np.column_stack([pitch,roll,twist])*(1-.85*gesture[:,None])*self.gain
        for bone,parent,ratio,advance in [('上半身',None,.5,.39),('上半身1','上半身',.81,.25),('上半身2','上半身1',1,.14)]:
            original = smooth(self.before[bone],21)
            pose = shift(original,advance)@Rotation.from_rotvec(flow*ratio).as_matrix()
            self.write(bone,pose,parent)
        face = shift(smooth(self.before['頭'],32),.23)
        self.write('首',blend(self.after['上半身2'],face,.49),'上半身2')
        self.write('頭',face,'首')

    def arm(self,side):
        sign = 1 if side=='.L' else -1
        shoulder,upper,elbow,twist,wrist = [label+side for label in ('肩','腕','ひじ','手捩','手首')]
        chest = self.after['上半身2']
        prior = self.before['上半身2']
        delta = chest@transpose(prior)
        first = transform(self.before[upper],unit(self.head(elbow)-self.head(upper)))
        reach = transform(transpose(prior),first)
        raised = blur(reach[:,2],2.1)
        ahead = blur(reach[:,1],2.)
        movement = np.column_stack([raised*0,-sign*.084*(raised-blur(raised,7)),sign*.09*(ahead-blur(ahead,8))])
        crossing = window(33.36,33.53,.24) if self.actor==1 else np.zeros(FRAMES)
        ease = (1-.94*self.gesture)*(1-self.guard)*(1-crossing)
        collar = shift(smooth(self.before[shoulder],18),.63)
        collar = blend(collar,self.before[shoulder],crossing)
        self.write(shoulder,delta@collar@Rotation.from_rotvec(movement*ease[:,None]).as_matrix(),'上半身2')
        for bone,parent,strength,advance,influence in [(upper,shoulder,22,.19,.32),(elbow,upper,24,-.1,.21),
                                                      (twist,elbow,34,-.3,.18),(wrist,twist,34,-.52,.18)]:
            old = self.before[bone]
            base = smooth(old,strength)
            extra = window(162.65,163.41,.27)+window(141.32,141.76,.19)
            base = blend(base,smooth(old,90),extra)
            pose = blend(base,shift(base,advance*self.gain),ease)
            pose = blend(pose,delta@pose,influence*ease)
            pose = blend(pose,old,.7*self.gesture)
            pose = blend(pose,delta@old,crossing)
            self.write(bone,pose,parent)
        for key,values in self.motion.items():
            if not key.startswith(self.prefix) or '指' not in key or not key.endswith(side+'/q'):
                continue
            phase = {'０':0,'１':.1,'２':.28,'３':.54}[key[-5]]
            soft = unit(fair(values,14))
            delayed = soft-blur(np.gradient(soft,axis=0),1.55)*phase
            self.motion[key] = unit(values+(delayed-values)*ease[:,None])


def profile_for(solver,foot):
    return solver.sole*[1 if foot.endswith('.L') else -1,1,1]-solver.head(foot)


def main():
    destination.mkdir(exist_ok=True)
    motion = read(source/'dance_motion.npz')
    tests = read(source/'dance_targets.npz')
    rigs = json.loads((OUT/'dance_rig.json').read_text(encoding='utf8'))
    for actor,(name,rig) in enumerate(rigs.items()):
        solver = Dancer(name,rig,actor,motion,tests)
        solver.stance()
        solver.torso()
        for side in SIDES:
            solver.arm(side)
    for key,values in motion.items():
        assert np.isfinite(values).all(),key
        if key.endswith('/q'):
            assert np.min(dot(values[:-1],values[1:]))>0,key
    np.savez_compressed(destination/'dance_motion.npz',**{key:values.astype('f') for key,values in motion.items()})
    np.savez_compressed(destination/'dance_targets.npz',**tests)
    for filename in ('reactions.npz','stage.json'):
        shutil.copyfile(source/filename,destination/filename)


if __name__=='__main__':
    main()
