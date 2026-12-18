import json
import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.linalg import solveh_banded
from scipy.spatial.transform import Rotation
from scipy.ndimage import maximum_filter1d

from dance_track import OUT,BASE,FRAMES,COCO,FOCAL,fill,blur,norm,unit,median,expand
from dance_solve import Retarget,stable,blend,basis,transform,transpose,limit
from dance_body_v2 import _elbow_frame
from dance_v2 import reads,aim,dot
from dance_v3 import SIDES,runs,plan,strides
from dance_v4 import Ensemble,window,TIME,pulses


DEST = OUT/'第六版'
SCALE = np.array([.994,1.282,1.201])
CAMERA = np.array([0,-6.92,.67])
TILT = .063
CAM_TO_WORLD = Rotation.from_euler('x',TILT-np.pi/2).as_matrix()
CONTACTS = [[(34.48,36.59),(183.49,192)],[(34.21,36.59),(183.46,192)]]


def keyed(keys):
    values = np.array(keys)
    return PchipInterpolator(values[:,0],values[:,1:],axis=0)(TIME.clip(values[0,0],values[-1,0]))


def unproject(pixels,depth):
    return np.concatenate([(pixels-[960,540])/FOCAL*depth[...,None],depth[...,None]],axis=-1)@CAM_TO_WORLD.T+CAMERA


def project(points):
    relative = (points-CAMERA)@CAM_TO_WORLD
    return relative[...,:2]/relative[...,2:]*FOCAL+[960,540]


def observations(tracks):
    points = np.load(DEST/'rtmpose60.npy').astype(float)
    indices = tracks['lookup']
    raw = np.load(BASE/'pose'/'mhr70.npy')[np.arange(len(indices))[:,None],indices].astype(float)
    poses,roots = [],[]
    for actor in range(3):
        bad = tracks['interpolated'][actor]
        torso = fill(raw[:,actor,9:11].mean(1),bad)
        depth = torso[:,2]
        depth = fill(depth,abs(depth-median(depth,7))>.42)
        depth = expand(blur(median(depth,3),1.75),2.6)
        depth *= [1.,.995,1.035][actor]
        pose = tracks['local'][actor].astype(float)
        reference = points[:,actor]
        center = expand(torso[:,:2]/torso[:,2:]*FOCAL+[960,540],1.05)
        observed = blur(reference[:,11:13,:2].mean(1),2.2)[::2]+[0,10]
        certainty = np.clip((55-norm(observed-center))/30,0,1)*(1-expand(bad.astype(float),1.6))
        center += (observed-center)*blur(certainty,1.4)[:,None]*.72
        root = unproject(center,depth)
        relative = pose@CAM_TO_WORLD
        world = relative[:,COCO]+(root-CAMERA)[:,None]@CAM_TO_WORLD
        approx = world[:,:,:2]/world[:,:,2:]*FOCAL+[960,540]
        coords = reference[:,:,:2]
        error = norm(coords-np.repeat(approx,2,axis=0))
        quality = np.clip((reference[:,:,2]-.35)/.30,0,1)*np.clip((95-error)/55,0,1)
        quality *= 1-np.repeat(expand(bad.astype(float),1.4),2)[:,None]
        weighted = blur((coords-np.repeat(approx,2,axis=0))*quality[:,:,None],2.15)[::2]
        corrected = approx+weighted/[1.45,1.55]
        measured = unproject(corrected,world[:,:,2])-root[:,None]
        for index,joint in enumerate(COCO):
            if index in [11,12]:
                continue
            delta = measured[:,index]-pose[:,joint]
            if index in [9,10]:
                pose[:,joint-20:joint+1] += delta[:,None]
            elif index in [15,16]:
                start = 15+3*(index-15)
                pose[:,start:start+3] += delta[:,None]
                pose[:,joint] += delta
            else:
                pose[:,joint] += delta
        root[:,1] = blur(root[:,1],5.7)
        poses.append(pose)
        roots.append(root[:,:2])
    roots = np.stack(roots)
    for actor in range(3):
        roots[actor,:,1] = np.clip(roots[actor,:,1],-1.58,2.43)
    guide = keyed([(115.4,-.17,1.05,-.72),(115.8,.02,1.48,-.84),(116.16,.28,1.77,-.94),
                   (116.5,.43,1.62,-1.15),(116.9,.63,1.23,-1.23),(117.4,.55,.97,-.96)])
    roots[:,:,1] += window(115.72,117.06,.4)*(guide.T-roots[:,:,1])
    alignment = keyed([(115.6,-.46,.34),(116.03,-.15,-.01),(116.27,-.045,-.04),(116.5,.04,-.03),(116.87,.32,-.22)])
    roots[:2,:,0] += window(115.99,116.57,.33)*(alignment.T-roots[:2,:,0])
    for actor,sign in [(0,1),(2,-1)]:
        roots[actor,:,0] += sign*(.075*window(6.95,7.95,.46)+.04*window(22.97,24.03,.25))
    for start,end,depths in [(34.63,36.54,[.10,.19,.10]),(183.58,192,[.47,.53,.47])]:
        weight = window(start,end,.43)
        roots[:,:,1] += weight*(np.array(depths)[:,None]-roots[:,:,1])
        roots[:,:,0] *= 1-.034*weight
    for repeat in range(3):
        for first,second in [(0,1),(1,2),(0,2)]:
            delta = roots[first]-roots[second]
            penetration = np.maximum(.55-norm(delta),0)
            adjustment = blur(unit(delta)*penetration[:,None],2.8)*.5
            roots[first] += adjustment
            roots[second] -= adjustment
    return poses,blur(roots.transpose(1,0,2),1.25).transpose(1,0,2)


def ground_pivot(ankle,rotation,profile,clearance,refined=False,lock=None):
    sole = profile@transpose(rotation)
    height = sole[:,:,2]
    vertex = np.maximum(height[:-1],height[1:]).argmin(1)
    frames = np.arange(len(vertex))
    step = sole[frames+1,vertex,:2]-sole[frames,vertex,:2]+np.diff(ankle[:,:2],axis=0)
    contact = np.maximum(clearance[1:],clearance[:-1])
    strength = 38*np.exp(-(contact/.015)**3)
    if refined:
        strength = 87*np.exp(-(contact/.019)**4)
        strength *= 1+2.4*(window(100.76,101.38,.24)+window(174.3,174.95,.21))[:-1]
        strength *= 1+1.8*(window(34.93,35.36,.21)+window(97.04,97.25,.14))[:-1]
    if lock is not None:
        strength *= 1+lock[:-1]*4.5
    diagonal = 1+np.r_[0,strength]+np.r_[strength,0]
    rhs = np.diff(np.pad(step*strength[:,None],((1,1),(0,0))),axis=0)
    bands = np.vstack([diagonal,np.r_[-strength,0],np.zeros(FRAMES)])
    penalty = 3.5
    if refined:
        penalty = 5.2+11*window(96.56,97.46,.22)[1:-1]
        curvature = np.diff(ankle[:,:2],n=2,axis=0)
        rhs -= np.diff(np.pad(curvature*penalty[:,None],((2,2),(0,0))),n=2,axis=0)
    for offset,coefficient in enumerate([1,-2,1]):
        for second in range(offset,3):
            bands[second-offset,offset:offset+FRAMES-2] += penalty*coefficient*[1,-2,1][second]
    shift = solveh_banded(bands,rhs,lower=True)
    result = blur(shift,.87 if refined else 1.05)
    if refined:
        fixed = window(34.97,35.34,.16)+window(97.08,97.22,.13)
        if lock is not None:
            fixed = np.maximum(fixed,lock)
        result += fixed[:,None]*(blur(shift,.48)-result)
    return result


class Reference(Ensemble):
    lock = None
    refined = False

    def bounce(self,origin,pivot,middle,pelvis):
        point = origin-transform(pelvis,middle-pivot)+self.head('上半身')-pivot
        for parent,child in [('上半身','上半身1'),('上半身1','上半身2'),('上半身2','腕.L')]:
            offset = self.head(child)-self.head(parent)
            if child=='腕.L':
                offset[0] = 0
            point += transform(self.world[parent],offset)
        shoulder = point*self.scale
        depth = (shoulder-CAMERA)@CAM_TO_WORLD[:,2]
        miss = (project(shoulder)[:,1]-self.pixels[:,5:7,1].mean(1))*depth/FOCAL/self.scale
        dynamic = (miss-blur(miss,10))*self.trust
        dynamic = blur(.077*np.tanh(dynamic/.077),1.13)
        return dynamic*(1-self.bow)*window(4.4,185.6,.42)

    def spine(self):
        Retarget.spine(self)
        pose = self.pose
        self._dance = np.ones(FRAMES)
        chest = self.world['上半身2']
        pelvis = self.world['下半身']
        bow = keyed([(35.72,0,0,0),(35.96,.56,.24,.08),(36.21,1,.91,.8),(36.42,1,1,1),
                     (36.62,.2,.23,.39),(36.85,0,0,0),(185.59,0,0,0),(185.88,.52,.52,.47),(186.14,1,1,1),(190.76,1,1,1)])[:,self.actor]
        self.bow = bow
        lean = .27*bow+.11*window(7.08,7.9,.34)
        chest = chest@Rotation.from_euler('x',lean[:,None]).as_matrix()
        pelvis = pelvis@Rotation.from_euler('x',(.32*bow)[:,None]).as_matrix()
        self.rotation('下半身',pelvis)
        for bone,parent,weight in [('上半身',None,.83),('上半身1','上半身',.97),('上半身2','上半身1',1.)]:
            self.rotation(bone,blend(pelvis,chest,weight),parent)
        face = basis(pose[:,3]-pose[:,4],pose[:,3:5].mean(1)-pose[:,0])
        head = chest@limit(transpose(chest)@stable(face,1.45),1.32)
        head = head@Rotation.from_euler('x',(.14*bow)[:,None]).as_matrix()
        self.rotation('首',blend(chest,head,.43),'上半身2')
        self.rotation('頭',head,'首')
        gaze = Rotation.from_matrix(transpose(chest)@head).as_rotvec()[:,2]
        self.look = np.clip(np.interp(TIME+.055,TIME,blur(gaze,1.8))*.14,-.14,.14)
        self.joy = pulses([8.9,23.5,35.46,56.7,83.75,120.2,143.5,184.72],.16)*.48
        self.spark = np.clip(abs(gaze)*.52,0,.62)

    def legs(self):
        pose = self.pose
        pelvis = self.world['下半身']
        pivot = self.head('下半身')
        middle = (self.head('足.L')+self.head('足.R'))*.5
        offsets = np.stack([transform(pelvis,self.head('足'+suffix)-middle) for suffix in SIDES],axis=1)
        soles = pose[:,15:21].reshape(FRAMES,2,3,3)
        heights = soles[:,:,:,2].min(2)
        difference = heights-heights.min(1)[:,None]
        observed = self.pixels[:,15:,1].max(1)
        shoulder = self.pixels[:,5:7,1].mean(1)
        ankle_lift = blur(maximum_filter1d(blur(observed,2),size=17)-observed,1.35)
        torso_lift = blur(maximum_filter1d(blur(shoulder,2),size=17)-shoulder,1.35)
        flight = np.clip((np.minimum(ankle_lift,torso_lift)-14)/310,0,.17)/self.scale
        flight *= np.clip((.17-difference.max(1))/.11,0,1)*self.visible.min(1)
        for start,stop in runs(flight>.012):
            if stop-start>10 or flight[start:stop].max()<.028:
                flight[start:stop] = 0
        flight = blur(flight,1.45)
        apex = [31.79,31.025,31.475][self.actor]
        phase = (TIME-apex)/[.189,.209,.166][self.actor]
        jump = blur(np.maximum(0,1-phase**2),.85)
        air = window(apex-.16,apex+.16,.17)
        flight = flight*(1-air)+jump*[.237,.302,.164][self.actor]/self.scale
        if self.refined:
            flight = self.takeoff(flight)
        ankles,feet,clearances,lengths,ideals = [],[],[],[],[]
        for side,suffix in enumerate(SIDES):
            upper,knee,foot = [name+suffix for name in ('足','ひざ','足首')]
            thigh,shin = self.head(knee)-self.head(upper),self.head(foot)-self.head(knee)
            lengths.append(norm(thigh)+norm(shin))
            femur = unit(pose[:,11+side]-pose[:,9+side])*norm(thigh)
            tibia = unit(pose[:,13+side]-pose[:,11+side])*norm(shin)
            displacement = offsets[:,side]+femur+tibia
            desired = self.xy+displacement[:,:2]
            clearance = blur(np.maximum(difference[:,side]-.018,0),1.15)/self.scale
            sole = soles[:,side]
            forward = unit(sole[:,:2].mean(1)-sole[:,2])
            heading = -pelvis[:,:,1]
            right = pelvis[:,:,0]
            yaw = np.unwrap(np.arctan2(heading[:,0],-heading[:,1]))
            yaw += np.clip(np.arctan2(dot(forward,right),np.maximum(.16,dot(forward,heading))),-1.22,1.22)
            pitch = np.clip(-np.arcsin(forward[:,2])-.045,-.47,1.32)
            pitch *= np.clip(clearance*11+.68*abs(pitch),0,1)
            rotation = Rotation.from_euler('ZX',np.column_stack([blur(yaw,1.55),blur(pitch,1.25)])).as_matrix()
            profile = self.sole*[1-2*side,1,1]-self.head(foot)
            altitude = clearance+.00525-(rotation[:,2]@profile.T).min(1)
            ankles.append(np.column_stack([desired,altitude]))
            feet.append(rotation)
            clearances.append(clearance)
            ideals.append(altitude-displacement[:,2])
        ankles = np.stack(ankles,axis=1)
        clearances = np.stack(clearances,axis=1)
        states = plan(ankles[:,:,:2],clearances,self.visible,self.xy)
        for side,suffix in enumerate(SIDES):
            path,lift,rotation = strides(ankles[:,side,:2],clearances[:,side],feet[side],self.visible[:,side],
                                         states==side+1,self.xy+offsets[:,side,:2])
            hip = self.xy+offsets[:,side,:2]
            stride = path-hip
            cap = (.405+.16*np.clip(clearances[:,side]*6,0,1))/self.scale
            excess = .021*np.logaddexp(0,(norm(stride)-cap)/.021)
            path -= blur(unit(stride)*excess[:,None],1.45)*.72
            if self.actor==1:
                spread = keyed([(30.79,.083),(30.9,.127),(31.03,.195),(31.19,.344),(31.35,.355)])[:,0]
                jump_path = self.xy+np.column_stack([(1-2*side)*spread,.36*jump])/self.scale
                path += (jump_path-path)*air[:,None]
            if self.actor!=2:
                rotation = rotation@Rotation.from_euler('x',(.52*jump)[:,None]).as_matrix()
            if self.refined:
                path,lift,rotation = self.step(side,path,lift,rotation,air)
            feet[side] = stable(rotation,1.5)
            profile = self.sole*[1-2*side,1,1]-self.head('足首'+suffix)
            ankles[:,side,:2] = blur(path,1.24)
            clearances[:,side] = lift
            ankles[:,side,2] = .00525-(feet[side][:,2]@profile.T).min(1)
        travel = norm(np.gradient(ankles[:,:,:2],axis=0))*30
        swing = np.clip((travel-.105)/.54,0,1)*np.clip((travel-travel[:,::-1]+.02)/.18,0,1)
        clearances -= clearances.min(1)[:,None]
        clearances = blur(np.maximum(clearances,.037*swing),1.48)
        common = blur(clearances.min(1),1.24)
        clearances -= np.minimum(common*.5,clearances.min(1)*.69)[:,None]
        tuck = np.array([[.109,.085],[.22,.11],[.027,.006]])[self.actor]
        clearances += air[:,None]*(jump[:,None]*tuck/self.scale-clearances)
        if self.refined:
            clearances = self.landing(clearances,ankles)
        ankles[:,:,2] = blur(ankles[:,:,2]+clearances,.82)
        pressure = np.exp(-clearances*39)
        support = (pressure[:,:,None]*(ankles[:,:,:2]-offsets[:,:,:2]-self.xy[:,None])).sum(1)
        self.xy = blur(self.xy+blur((support*.13).clip(-.046,.046),2),1.45)
        if self.refined:
            self.balance()
        ideal = (np.stack(ideals,axis=1)*pressure).sum(1)/pressure.sum(1)
        delta = ankles[:,:,:2]-self.xy[:,None]-offsets[:,:,:2]
        extension = .991-.015*np.clip(blur(travel,2.1)/1.55,0,1)
        if self.refined:
            extension = .995-.017*np.clip(blur(travel,2.1)/1.55,0,1)
        reach = np.sqrt(np.maximum((np.array(lengths)*extension)**2-norm(delta)**2,.001))
        ceiling = (ankles[:,:,2]+reach-offsets[:,:,2]).min(1)
        times = np.arange(FRAMES)
        ceiling = np.minimum.reduce([ceiling[(times+step).clip(0,FRAMES-1)]+.003*step**2 for step in range(-4,5)])
        provisional = np.minimum(ideal-.018*self.bow,ceiling)
        response = self.bounce(np.column_stack([self.xy,provisional+flight]),pivot,middle,pelvis)
        settle = pulses([apex-.265,apex+.251],.091)*.042/self.scale
        desired = provisional+response*.93*(1-air)-settle
        if self.refined:
            desired = self.weight_shift(provisional,response,air,settle)
        rebound = blur(np.maximum(desired-ceiling,0),1.15)
        for side,suffix in enumerate(SIDES):
            roll = np.minimum(rebound*7.7,.36)*np.exp(-clearances[:,side]*18)
            if self.refined:
                roll = blur(.39*np.tanh(rebound*7.7/.39)*np.exp(-clearances[:,side]*18),1.03)
            feet[side] = feet[side]@Rotation.from_euler('x',roll[:,None]).as_matrix()
            profile = self.sole*[1-2*side,1,1]-self.head('足首'+suffix)
            raised = .00525-(feet[side][:,2]@profile.T).min(1)
            ankles[:,side,2] = blur(raised+clearances[:,side],.83)
            ankles[:,side,:2] += ground_pivot(ankles[:,side],feet[side],profile,clearances[:,side]+flight,self.refined,self.lock)
        delta = ankles[:,:,:2]-self.xy[:,None]-offsets[:,:,:2]
        reach = np.sqrt(np.maximum((np.array(lengths)*extension)**2-norm(delta)**2,.001))
        raised = (ankles[:,:,2]+reach-offsets[:,:,2]).min(1)
        if self.refined:
            raised = np.minimum.reduce([raised[(times+step).clip(0,FRAMES-1)]+.0021*step**2 for step in range(-5,6)])
        ceiling = np.minimum(raised,ceiling+rebound)
        height = np.minimum(desired,ceiling)
        target = ([1.105,1.124,1.187][self.actor]/self.scale-flight)
        height += jump*np.minimum(target-height,.035)
        for sigma in (1.5,1.2):
            height = np.minimum(blur(height,sigma),ceiling)
        height = blur(height,1.77)
        height -= np.sqrt(blur(np.maximum(height-ceiling,0)**2,2.12)*5.5)
        if self.refined:
            height = self.suspension(desired,ceiling,height,air,ankles-offsets,lengths)
        origin = np.column_stack([self.xy,height+flight])
        ankles[:,:,2] += flight[:,None]
        self.results['root/p'] = origin-pivot-transform(pelvis,middle-pivot)
        self.test['hips'] = origin
        for side,suffix in enumerate(SIDES):
            upper,knee,foot = [name+suffix for name in ('足','ひざ','足首')]
            thigh,shin = self.head(knee)-self.head(upper),self.head(foot)-self.head(knee)
            vector = ankles[:,side]-origin-offsets[:,side]
            axis,distance = unit(vector),norm(vector)
            source = pose[:,11+side]-pose[:,9+side]
            direction = unit(pose[:,13+side]-pose[:,9+side])
            bend = source-direction*dot(source,direction)[:,None]
            pole = -pelvis[:,:,1]*.68-feet[side][:,:,1]*.32
            frame = stable(basis(axis,blur(bend,1.55)+pole*.092),2.22)
            frame = aim(frame[:,:,0],axis)@frame
            along = (distance**2+norm(thigh)**2-norm(shin)**2)/(2*distance)
            angle = np.arccos((along/norm(thigh)).clip(-1,1))
            back = np.arccos(((distance-along)/norm(shin)).clip(-1,1))
            femur = frame@Rotation.from_euler('z',angle[:,None]).as_matrix()@basis(thigh,[0,-1,0]).T
            tibia = frame@Rotation.from_euler('z',-back[:,None]).as_matrix()@basis(shin,[0,-1,0]).T
            self.rotation(upper,femur,'下半身')
            self.rotation(knee,tibia,upper)
            self.rotation(foot,feet[side],knee)
            self.test['ankle'+suffix] = ankles[:,side]
            self.test['clearance'+suffix] = clearances[:,side]+flight
            self.test['contact'+suffix] = self.test['clearance'+suffix]<.008

    def arm(self,side):
        suffix = SIDES[side]
        sign = 1-2*side
        shoulder,arm,elbow,wrist = [part+suffix for part in ('肩','腕','ひじ','手首')]
        upper,lower,palm = self.segments(suffix)
        pose = self.pose
        chest = self.world['上半身2']
        first = unit(pose[:,7+side]-pose[:,5+side])
        captured = pose[:,(62,41)[side]]-pose[:,7+side]
        second = unit(captured)
        local = transform(transpose(chest),first)
        lift = np.clip((local[:,2]+.52)*.23,-.1,.39)
        angles = np.column_stack([np.zeros(FRAMES),-sign*lift,sign*.24*local[:,1]])
        self.rotation(shoulder,stable(chest@Rotation.from_rotvec(angles).as_matrix(),.9),'上半身2')
        if self.refined:
            first,second = self.fit_arm(side,first,second)
        marker = pose[:,65+side]-pose[:,63+side]
        frame,fore = _elbow_frame(first,second,marker,norm(captured))
        frame = aim(frame[:,:,0],first)@frame
        fore = aim(fore[:,:,0],second)@fore
        softness = .74 if self.refined else 1.05
        upper_world = stable(frame@basis(upper,[0,-1,0]).T,softness)
        forearm = stable(fore@basis(lower,[0,-1,0]).T,softness)
        self.rotation(arm,upper_world,shoulder)
        self.rotation(elbow,forearm,arm)
        self.hands(side,forearm,lower)
        twisted = self.world['手捩'+suffix]
        gesture = self.world[wrist]
        if self.actor!=1 and side!=self.actor//2:
            weight = window(23.06,24.01,.31)
            direction = np.tile(unit(np.array([-sign*.97,-.09,-.12])),(FRAMES,1))
            target = aim(transform(twisted,unit(palm)),direction)@twisted
            gesture = blend(gesture,target,weight)
        if side==1 or self.actor==2:
            weight = window(7.24,7.6,.24)*.84
            direction = np.tile(unit(np.array([1-self.actor,-.24 if self.actor!=1 else -1,.08])),(FRAMES,1))
            target = aim(transform(twisted,unit(palm)),direction)@twisted
            gesture = blend(gesture,target,weight)
        self.rotation(wrist,twisted@limit(transpose(twisted)@gesture,1.18),'手捩'+suffix)


def link(first,second,pair):
    left = first.start('.L')*first.scale
    right = second.start('.R')*second.scale
    lengths = [sum(map(norm,actor.segments(side)))*actor.scale for actor,side in [(first,'.L'),(second,'.R')]]
    shift = pair*.04
    keys = [(34.15,574),(34.48,635),(34.89,637),(35.05,473),(35.22,304),(35.54,313),(35.68,321),
            (35.82,451),(35.97,633),(36.18,686),(36.6,685),(183.35,568),(183.85,575),(184.08,528),
            (184.3+shift,340),(184.51,303),(184.94,301),(185.11,350),(185.36,507),(185.71,650),(185.94,659),(186.48,621),(190.76,620)]
    target = keyed(keys)[:,0]
    target += pair*keyed([(34.15,0),(34.6,-37),(34.96,-24),(35.23,0),(35.65,-11),(35.91,-46),(36.6,-26),(183.4,-18),(184.5,0),(186,0),(186.5,10)])[:,0]
    weight = sum(window(start,stop,.27) for start,stop in CONTACTS[pair])
    center = left+(right-left)*(lengths[0]/sum(lengths))
    center[:,1] -= .12+.08*(window(36.12,36.57,.31)+window(185.77,192,.51))
    desired = unproject(np.column_stack([np.full(FRAMES,960),target]),(center-CAMERA)@CAM_TO_WORLD[:,2])
    center[:,2] = desired[:,2]
    span = np.minimum.reduce([length**2-(center[:,0]-origin[:,0])**2-(center[:,2]-origin[:,2])**2 for origin,length in zip((left,right),lengths)])
    center[:,1] -= blur(np.sqrt(np.maximum(span,0)),1.85)*.57
    center = blur(center,1.3)
    for repeat in range(6):
        for origin,length in zip((left,right),lengths):
            delta = center-origin
            center -= unit(delta)*(.015*np.logaddexp(0,(norm(delta)-length*.987)/.015))[:,None]
        center = blur(center,.76)
    offset = np.array([-.013,.015,0]) if first.refined else np.array([-.003,.013,0])
    first.pose_arm(0,(center-offset)/first.scale,weight,True)
    second.pose_arm(1,(center+offset)/second.scale,weight,True)
    for solver,suffix,sign in [(first,'.L',1),(second,'.R',-1)]:
        if solver.refined:
            solver.grasp(suffix,sign,weight)
            continue
        palm = solver.segments(suffix)[2]
        radial = solver.head('人指１'+suffix)-solver.head('小指１'+suffix)
        axis = -sign*basis(palm,radial)[:,1]
        for finger,strength in zip('人中薬小',[.88,1,1,.94]):
            for number,angle in zip('１２３',[.81,1.21,.62]):
                bone = finger+'指'+number+suffix
                grip = Rotation.from_rotvec(np.tile(axis*angle*strength,(FRAMES,1))).as_matrix()
                solver.rotation(bone,blend(solver.world[bone],grip,weight))


def main(model=Reference,destination=DEST):
    destination.mkdir(exist_ok=True)
    tracks,measured,valid,cues = reads()
    poses,roots = observations(tracks)
    rigs = json.loads((OUT/'dance_rig.json').read_text(encoding='utf8'))
    points = np.load(DEST/'rtmpose60.npy').astype(float)
    cast = []
    for actor,(name,rig) in enumerate(rigs.items()):
        solver = model(name,rig,poses[actor],roots[actor]/SCALE[actor])
        solver.positions = roots
        solver.scores = blur(points[:,actor,:,2],2.6)[::2]
        solver.scale = SCALE[actor]
        solver.pixels = blur(points[:,actor,:,:2],2.1)[::2]
        solver.trust = (1-expand(tracks['interpolated'][actor].astype(float),2.2))*np.clip((blur(points[:,actor,5:7,2].min(1),3.3)[::2]-.38)*3,0,1)
        solver.visible = np.clip(blur(points[:,actor,15:,2],3)[::2]*1.35,.15,1)*(1-.85*expand(tracks['interpolated'][actor].astype(float),1.6)[:,None])
        solver.measurements,solver.confidence,solver.cues = measured,valid,cues
        solver.solve(actor)
        cast.append(solver)
    for pair in (0,1):
        link(cast[pair],cast[pair+1],pair)
    result,checks,reactions = {},{},{}
    for actor,solver in enumerate(cast):
        reactions[str(actor)] = np.column_stack([solver.look,solver.joy,solver.spark])
        for key,values in solver.results.items():
            assert np.isfinite(values).all(),key
            if key.endswith('/q') and key.startswith(('腕','ひじ','手','親指','人指','中指','薬指','小指')):
                linked = ('.L/' in key and actor<2) or ('.R/' in key and actor>0)
                protect = np.zeros(FRAMES)
                if linked:
                    pair = actor if '.L/' in key else actor-1
                    protect = sum(window(start,stop,.13) for start,stop in CONTACTS[pair])
                sigma = 1.52 if '指' in key or '手' in key else 1.03
                if solver.refined:
                    sigma = 1.23 if '指' in key or '手' in key else .75
                soft = unit(blur(values,sigma))
                peak = np.pad(norm(np.diff(soft,n=2,axis=0)),1)
                rapid = np.clip(blur(np.clip((peak-.02)*22,0,1),2.)*2.2,0,1)
                soft = unit(soft+(blur(soft,1.52 if solver.refined else 1.85)-soft)*rapid[:,None])
                values = unit(soft+(values-soft)*protect[:,None])
                if solver.refined:
                    values = solver.occlusion_keys(key,values)
            result[solver.name+'/'+key] = np.float32(values)
        checks.update({solver.name+'/'+key:value for key,value in solver.test.items()})
    np.savez_compressed(destination/'dance_motion.npz',**result)
    np.savez_compressed(destination/'dance_targets.npz',**checks)
    np.savez_compressed(destination/'reactions.npz',**reactions)
    (destination/'stage.json').write_text(json.dumps(dict(scale=SCALE.tolist(),camera=CAMERA.tolist(),tilt=TILT,focal=FOCAL)),encoding='utf8')


if __name__=='__main__':
    main()
