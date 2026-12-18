import json
import numpy as np
from scipy.spatial.transform import Rotation

from dance_track import BASE, FRAMES, OUT, blur, norm, unit
from dance_solve import basis, blend, limit, stable, transform, transpose
from dance_v2 import reads, aim, dot
from dance_v3 import Stepping, visibility, SIDES


DEST = OUT/'第四版'
TIME = np.arange(FRAMES)/30
BEATS = np.load(BASE/'pose'/'beats.npy')
PHASE = np.interp(TIME,BEATS,np.arange(len(BEATS)))*np.pi
LINKS = [(34.61,35.12,35.6,36.12,36.54),(183.63,184.32,185.06,185.71,192)]
LOOKS = [
    (5.94,8.85,(1,0,1)),(9.23,11.68,(1,2,1)),(12.1,14.8,(1,0,1)),
    (15.16,16.15,(1,2,1)),(17.1,18.7,(1,0,1)),(19.03,19.78,(1,0,None)),
    (20.35,21.12,(None,2,1)),(21.51,22.25,(1,2,1)),(22.84,24.13,(1,None,1)),
    (27.35,28.55,(1,0,0)),(29.28,30.41,(2,0,0)),(32.21,33.65,(1,None,1)),
    (34.09,34.77,(1,2,1)),(37.42,38.46,(2,2,None)),(41.42,42.08,(2,2,None)),
    (45.45,46.14,(1,0,0)),(52.26,53.03,(1,None,1)),(64.37,65.28,(1,None,1)),
    (73.88,75.25,(1,None,1)),(75.78,77.16,(None,0,0)),(79.23,80.58,(2,2,None)),
    (82.68,83.52,(1,0,1)),(85.5,86.02,(1,None,1)),(89.31,90.17,(None,0,1)),
    (91.03,91.77,(1,2,None)),(97.8,99.04,(1,0,0)),(99.56,101.44,(2,0,0)),
    (103.35,104.87,(None,0,0)),(106.2,107.64,(1,0,0)),(109.84,111.42,(2,2,None)),
    (112.34,113.89,(2,0,None)),(116.52,117.31,(2,2,None)),(120.52,121.17,(1,None,1)),
    (130.65,131.98,(1,0,1)),(132.31,132.96,(1,2,1)),(136.75,137.78,(1,None,1)),
    (144.23,144.86,(1,None,1)),(151.62,152.4,(1,0,1)),(159.3,160.12,(1,2,1)),
    (170.34,171.32,(1,None,1)),(176.74,177.71,(None,0,1)),(178.22,178.86,(1,2,None)),
    (182.86,183.94,(1,0,1))]


def ramp(start,stop):
    progress = np.clip((TIME-start)/(stop-start),0,1)
    return progress**2*(3-2*progress)


def window(start,stop,edge=.25):
    return ramp(start-edge,start)*(1-ramp(stop,stop+edge))


def pulses(times,width):
    return np.maximum.reduce([np.exp(-((TIME-instant)/width)**2) for instant in times])


def formation(roots):
    result = roots.copy()
    for start,end,radius,depth,edge in [(6.6,18.69,.93,.02,.63),(23.04,24.13,.68,-.23,.45),
                                        (34.73,36.57,.73,.37,.65),(183.6,192,.73,.52,.54)]:
        positions = np.array([[-radius,depth],[0,depth],[radius,depth]])
        for actor in range(3):
            if actor==1 and start<10:
                continue
            if actor==1 and start==23.04:
                positions[actor,1] = .16
            weight = window(start,end,edge)[:,None]
            result[actor] += weight*(positions[actor]-result[actor])
    return result


class Ensemble(Stepping):
    def spine(self):
        super().spine()
        delay = [.035,0,.058][self.actor]
        facing = np.zeros(FRAMES)
        attention = np.zeros(FRAMES)
        for start,end,partners in LOOKS:
            target = partners[self.actor]
            if target is None:
                continue
            weight = window(start+delay,end+delay,.31)
            direction = self.positions[target]-self.xy
            local = transform(transpose(self.world['上半身2']),np.column_stack([direction,np.zeros(FRAMES)]))
            yaw = np.arctan2(local[:,0],np.maximum(-local[:,1],.32))
            facing += weight*blur(yaw,2.1).clip(-1.19,1.19)
            attention = np.maximum(attention,weight)
        self.focus = attention
        self.look = np.interp(TIME+.073,TIME,facing)*.164
        self.joy = pulses(np.array([8.92,13.85,19.94,22.12,24,27.94,32.74,35.48,43.04,56.72,69.05,
                                  77.46,80.83,85.35,92.19,101.65,108.88,114.05,119.79,132.07,143.52,
                                  155.88,164.09,171.76,179.38,184.73])+delay*2,.167)
        self.energy = window(5.37,185.12,.6)*(1-.72*window(9.7,18.2,.5) if self.actor!=1 else 1)
        self.energy *= 1-.77*(window(22.94,24.02)+window(34.68,36.53)+window(183.45,192))
        self.phase = PHASE-delay*4.8
        self.bounce = (.5+.5*np.cos(2*self.phase-.48))**1.8
        self.spark = np.maximum(attention,self.energy*(.38+.58*self.bounce))
        sway = np.sin(self.phase+.27)*self.energy
        tilt = np.column_stack([(.047-.113*self.bounce)*self.energy,.086*sway,.067*np.cos(self.phase)*self.energy])
        if self.continuous:
            tilt *= [.28,.69,.56]
            self.rotation('下半身',stable(self.world['下半身'],1.6))
        tilt[:,2] += .23*facing
        tilt[:,1] += .085*facing
        tilt[:,0] -= .085*attention
        for bone,parent,weight in [('上半身',None,.55),('上半身1','上半身',.84),('上半身2','上半身1',1.)]:
            current = self.world[bone]
            accent = limit(transpose(stable(current,5.8))@current,.26)
            moved = Rotation.from_rotvec(tilt*weight).as_matrix()@blend(current,current@accent,(.10 if self.continuous else .44)*self.energy)
            if self.continuous:
                moved = stable(moved,1.5)
            self.rotation(bone,moved,parent)
        chest = self.world['上半身2']
        nod = np.column_stack([.079*np.sin(2*self.phase-.45)*self.energy,.133*sway+.105*self.joy,.045*sway])
        if self.continuous:
            nod *= [.26,.63,.7]
        head = self.world['頭']@Rotation.from_rotvec(nod).as_matrix()
        pitch = np.clip((1 if self.actor==1 else -1)*.16,-.2,.2)
        wanted = chest@Rotation.from_euler('ZYX',np.column_stack([.69*facing,.16*facing,np.full(FRAMES,-pitch)])).as_matrix()
        head = blend(head,wanted,attention*.91)
        head = chest@limit(transpose(chest)@head,1.21)
        if self.continuous:
            head = stable(head,1.65)
        self.rotation('首',blend(chest,head,.42),'上半身2')
        self.rotation('頭',head,'首')

    def compression(self):
        if self.continuous:
            return self.energy*(.016*self.bounce-.004)+.039*self.prep
        return self.energy*(.053*self.bounce-.014)+.045*self.prep

    def legs(self):
        jumps = [5.68,22.66,31.26,56.52,68.87,96.32,102.39,119.58,143.5,155.79]
        if self.actor!=1:
            jumps += [19.42 if self.actor==0 else 20.84]
        self.prep = pulses([stamp+offset for stamp in jumps for offset in (-.21,.2)],.107)
        super().legs()
        flight = np.maximum.reduce([np.maximum(0,1-((TIME-stamp)/.157)**2) for stamp in jumps])
        flight = blur(flight,1.2 if self.continuous else .68)*[.096,.123,.109][self.actor]
        self.results['root/p'][:,2] += flight
        self.test['hips'][:,2] += flight
        for suffix in SIDES:
            self.test['ankle'+suffix][:,2] += flight
            self.test['clearance'+suffix] += flight
            self.test['contact'+suffix] = self.test['clearance'+suffix]<.008

    def start(self,suffix):
        chain = ['上半身','上半身1','上半身2','肩'+suffix,'腕'+suffix]
        point = self.results['root/p']+self.head(chain[0])
        for parent,child in zip(chain,chain[1:]):
            point += transform(self.world[parent],self.head(child)-self.head(parent))
        return point

    def segments(self,suffix):
        names = [bone+suffix for bone in ('腕','ひじ','手首','中指１')]
        return [self.head(child)-self.head(parent) for parent,child in zip(names,names[1:])]

    def pose_arm(self,side,goal,weight,hold=False):
        suffix = SIDES[side]
        shoulder,arm,elbow,twist,wrist = [part+suffix for part in ('肩','腕','ひじ','手捩','手首')]
        upper,lower,palm = self.segments(suffix)
        sign = 1-2*side
        target = goal-self.start(suffix)
        axis = unit(target)
        first,last = norm(upper),norm(lower)+norm(palm)
        distance = norm(target).clip(.115,(first+last)*.998)
        along = (distance**2+first**2-last**2)/(2*distance)
        pole = np.tile([sign*.08,.97,-.58],(FRAMES,1))
        pole[:,2] += .41*np.clip(axis[:,2],0,1)
        if not hold:
            pole[:] = [sign*.16,.69,-.83]
            pole[:,2] += .65*np.clip(axis[:,2],0,1)
        plane = unit(pole-axis*dot(axis,pole)[:,None])
        elbow_offset = along[:,None]*axis+plane*np.sqrt(np.maximum(0,first**2-along**2))[:,None]
        forward = unit(distance[:,None]*axis-elbow_offset)
        normal = unit(np.cross(axis,-plane))
        def orient(vector,rest):
            return basis(vector,np.cross(normal,vector))@basis(rest,[0,-1,0]).T
        upper_frame = orient(unit(elbow_offset),upper)
        lower_frame = orient(forward,lower)
        hand_frame = aim(transform(lower_frame,unit(palm)),forward)@lower_frame
        for bone,parent,frame in [(arm,shoulder,upper_frame),(elbow,arm,lower_frame),(twist,elbow,lower_frame),(wrist,twist,hand_frame)]:
            result = blend(self.world[bone],frame,weight)
            transition = np.clip(4*weight*(1-weight),0,1)
            result = blend(result,stable(result,2.1),transition)
            self.rotation(bone,result,parent)
        if hold:
            axis = -sign*basis(palm,self.head('人指１'+suffix)-self.head('小指１'+suffix))[:,1]
            for finger in '人中薬小':
                for number,bend in zip('１２３',[.59,.98,.47]):
                    bone = finger+'指'+number+suffix
                    target = Rotation.from_rotvec(np.tile(axis*bend,(FRAMES,1))).as_matrix()
                    self.rotation(bone,blend(self.world[bone],target,weight))

    def arm(self,side):
        super().arm(side)
        suffix = SIDES[side]
        parent = '肩'+suffix
        if self.continuous:
            self.rotation(parent,stable(self.world[parent],1.45),'上半身2')
        for base,amount in [('腕',.24),('ひじ',.19),('手捩',.17),('手首',.16)]:
            bone = base+suffix
            current = self.world[bone]
            detail = limit(transpose(stable(current,3.7))@current,.41)
            self.rotation(bone,blend(current,current@detail,amount*self.energy*(.25 if self.continuous else 1)),parent)
            parent = bone
        if self.actor==1:
            return
        sign = 1-self.actor
        inner = side==self.actor//2
        origin = self.start(suffix)
        if inner:
            stretch = np.tile([sign*.39,-.15,-.38 if self.actor==0 else -.25],(FRAMES,1))
            self.pose_arm(side,origin+stretch,window(22.94,24.02,.32))
        else:
            stretch = np.tile([sign*.115,-.075,.41],(FRAMES,1))
            self.pose_arm(side,origin+stretch,window(22.99,24.02,.34))


def join(first,second):
    left,right = first.start('.L'),second.start('.R')
    reach = np.array([sum(map(norm,solver.segments(suffix))) for solver,suffix in [(first,'.L'),(second,'.R')]])
    weight = np.zeros(FRAMES)
    raise_hands = np.zeros(FRAMES)
    bow = np.zeros(FRAMES)
    for start,top,lower,bottom,end in LINKS:
        weight += window(start,end,.48 if first.continuous else .4)
        raise_hands += ramp(top-.37,top)*(1-ramp(lower,bottom))
        bow += window(bottom,end,.32)
    center = left+(right-left)*(reach[0]/reach.sum())
    goal = center.copy()
    goal[:,1] -= .115+.083*bow
    goal[:,2] += -.196+.51*raise_hands-.028*bow
    if first.continuous:
        goal = blur(goal,1.85)
    else:
        goal[:,2] = blur(goal[:,2],1.35)
    for repeat in range(12):
        for origin,length in zip((left,right),reach):
            delta = goal-origin
            distance = norm(delta)
            if first.continuous:
                distance = distance-.016*np.logaddexp(0,(distance-length*.965)/.016)
            else:
                distance = np.minimum(distance,length*.965)
            goal = origin+unit(delta)*distance[:,None]
    first.pose_arm(0,goal,weight,True)
    second.pose_arm(1,goal,weight,True)
    palms = []
    for solver,suffix in [(first,'.L'),(second,'.R')]:
        point = solver.start(suffix)
        for bone,vector in zip(('腕','ひじ','手首'),solver.segments(suffix)):
            point += transform(solver.world[bone+suffix],vector)
        palms.append(point)
    for start,top,lower,bottom,end in LINKS:
        interval = (TIME>=start)&(TIME<=end)
        print('joined',first.name,start,'peak gap mm',round(1000*norm(palms[0]-palms[1])[interval].max(),2),flush=True)


def main(continuous=False):
    destination = OUT/'第五版' if continuous else DEST
    destination.mkdir(exist_ok=True)
    tracks,measured,valid,cues = reads()
    rigs = json.loads((OUT/'dance_rig.json').read_text(encoding='utf8'))
    weights = visibility()
    roots = formation(tracks['roots'].astype(float))
    cast = []
    for actor,(name,rig) in enumerate(rigs.items()):
        body = tracks['local'][actor].astype(float)
        if not continuous:
            body += .32*(body-blur(body,2.7))
        solver = Ensemble(name,rig,body,roots[actor])
        solver.continuous = continuous
        solver.measurements,solver.confidence,solver.cues = measured,valid,cues
        solver.visible = weights[:,actor]
        solver.positions = roots
        solver.solve(actor)
        cast.append(solver)
    join(cast[0],cast[1])
    join(cast[1],cast[2])
    hold = sum(window(start-.035,end+.035,.27) for start,top,lower,bottom,end in LINKS)
    result,checks,reactions = {},{},{}
    for solver in cast:
        reactions[str(solver.actor)] = np.column_stack([solver.look,solver.joy,solver.spark])
        for key,values in solver.results.items():
            assert np.isfinite(values).all(),key
            if key.endswith('/q'):
                if continuous and key.startswith(('腕','ひじ','手','親指','人指','中指','薬指','小指')):
                    original = values
                    values = unit(blur(values,1.75 if key.startswith(('ひじ','手','腕')) else 1.45))
                    curvature = norm(np.diff(values,n=2,axis=0))
                    soften = blur(np.pad(np.clip((curvature-.019)*30,0,1),1),2.)
                    values = unit(values+(blur(values,1.8)-values)*np.minimum(1,2*soften[:,None]))
                    if ('.L/' in key and solver.actor<2) or ('.R/' in key and solver.actor>0):
                        values = unit(values+(original-values)*hold[:,None])
                speed = np.degrees(2*np.arccos(np.abs(dot(values[1:],values[:-1])).clip(0,1)))
                if speed.max()>29 and ('指' in key or key.startswith('ひじ')):
                    mix = blur(np.r_[0,speed>25].astype(float),1.35).clip(0,.5)*2
                    values = unit(values+(blur(values,1.1)-values)*mix[:,None])
                    speed = np.degrees(2*np.arccos(np.abs(dot(values[1:],values[:-1])).clip(0,1)))
                if speed.max()>30:
                    print(solver.actor,key,round(speed.max(),1),round(speed.argmax()/30,2),flush=True)
            result[solver.name+'/'+key] = np.float32(values)
        checks.update({solver.name+'/'+key:value for key,value in solver.test.items()})
    np.savez_compressed(destination/'dance_motion.npz',**result)
    np.savez_compressed(destination/'dance_targets.npz',**checks)
    np.savez_compressed(destination/'reactions.npz',**reactions)


if __name__=='__main__':
    import sys
    main('--v5' in sys.argv)
