import json
import numpy as np
from scipy.spatial.transform import Rotation
from dance_track import OUT, FRAMES, blur, unit, norm, identities
from dance_solve import transform, basis, stable, blend
from dance_v2 import Performance, reads, dot, aim

DEST = OUT/'第三版'
SIDES = ('.L','.R')


def runs(mask):
    edges = np.flatnonzero(np.diff(np.r_[False,mask,False].astype(int)))
    return edges.reshape(-1,2)


def visibility():
    _,observations = identities()
    weights = np.ones((FRAMES,3,2))
    with np.load(DEST/'SAM3'/'contours_cbw.npz') as data:
        masks = data['masks']
        for actor in range(3):
            for side in range(2):
                pose = observations[:,actor,15+side]
                valid = pose[:,2]>.62
                pixels = np.column_stack([np.interp(np.arange(FRAMES),np.flatnonzero(valid)*3,coord[valid]) for coord in pose[:,:2].T])
                for row,frame in enumerate(data['frame30']):
                    col,line = np.rint(pixels[frame]/2).astype(int)
                    hits = masks[row,:,line-5:line+6,col-5:col+6].any((1,2))
                    if not hits[actor]:
                        weights[frame,actor,side] = .12 if hits.any() else .38
    return blur(weights,1.1)


def plan(ankles,clearance,confidence,root):
    speed = norm(np.gradient(blur(ankles,1.05),axis=0))*30
    travel = norm(np.gradient(blur(root,2),axis=0))*30
    velocity = np.minimum(speed,2.6)*(.34+.66*confidence)
    moving = np.clip((travel-.28)/.68,0,1)
    planted = (velocity*1.7)**1.55 + 8*np.clip(clearance/.046,0,1)
    swing = .62 + .65*(speed<.23) - .44*moving[:,None]
    cost = np.column_stack((planted.sum(1),planted[:,1]+swing[:,0],planted[:,0]+swing[:,1]))
    integral = np.vstack([np.zeros(3),np.cumsum(cost,axis=0)])
    values = np.full((FRAMES+1,3),np.inf)
    previous = np.zeros((FRAMES+1,3,2),int)
    values[0] = 0
    for stop in range(1,FRAMES+1):
        source = values[stop-1]+[0,.45,.45]
        best = source.argmin()
        values[stop,0] = source[best]+cost[stop-1,0]
        previous[stop,0] = stop-1,best
        if stop<6:
            continue
        lengths = np.arange(6,min(stop,39)+1)
        starts = stop-lengths
        for state in (1,2):
            other = 3-state
            entry = np.minimum(values[starts,0]+1.55,values[starts,other]+1.15)
            preferred = 13-4*moving[stop-1]
            penalty = .095*(lengths-preferred)**2
            if clearance[stop-1,state-1]>.025:
                penalty *= .035
            prices = entry+integral[stop,state]-integral[starts,state]+penalty
            best = prices.argmin()
            start = starts[best]
            values[stop,state] = prices[best]
            previous[stop,state] = start,0 if values[start,0]+.4<values[start,other] else other
    states = np.zeros(FRAMES,int)
    stop,state = FRAMES,values[-1].argmin()
    while stop:
        start,prior = previous[stop,state]
        states[start:stop] = state
        stop,state = start,prior
    return states


def strides(ankle,clearance,rotation,confidence,air,hip):
    xy = ankle.copy()
    lifts = np.zeros(FRAMES)
    angles = np.unwrap(np.arctan2(rotation[:,1,0],rotation[:,0,0]))
    pitch = np.arctan2(rotation[:,2,1],rotation[:,2,2])
    yaw = angles.copy()
    roll = np.zeros_like(pitch)
    speed = norm(np.gradient(ankle,axis=0))*30
    for start,stop in runs(~air):
        part = slice(start,stop)
        weight = confidence[part]/(.24+speed[part])
        anchor = np.average(ankle[part],axis=0,weights=weight)
        pivot = np.average(angles[part],weights=weight)
        drift = blur(ankle[part],10)-anchor
        excess = np.maximum(norm(drift)-.065,0)
        xy[part] = anchor+unit(drift)*excess[:,None]
        yaw[part] = pivot+np.sign(angles[part]-pivot)*np.maximum(abs(angles[part]-pivot)-.14,0)
        roll[part] = 0
    for start,stop in runs(air):
        first,last = max(start-1,0),min(stop,FRAMES-1)
        part = slice(start,stop)
        phase = (np.arange(start,stop)-first)/max(1,last-first)
        arch = np.sin(np.pi*phase)**1.45
        progress = phase**3*(10-15*phase+6*phase**2)
        travel = norm(xy[last]-xy[first])
        path = xy[first]+progress[:,None]*(xy[last]-xy[first])
        detail = ankle[part]-path
        freedom = np.clip(clearance[part]*6+.21,.21,1)
        xy[part] = path+detail*(arch**2*freedom)[:,None]
        lifts[part] = arch*min(.125,.014+travel*.16)
        roll[part] = pitch[part]*arch + (.14+.13*min(travel,1))*np.sin(2*np.pi*phase)*arch
        yaw[part] = yaw[first]+progress*(yaw[last]-yaw[first])
        yaw[part] += (angles[part]-yaw[part])*arch*.63
    lifts = np.maximum(clearance,blur(lifts,.68))
    raised = blur(np.clip(clearance*7,0,1),1.25)*np.clip(clearance*32,0,1)
    roll += raised*(pitch-roll)
    xy += raised[:,None]*(ankle-xy)
    delta = xy-hip
    reach = .38+.16*raised
    xy = hip+delta*np.minimum(1,reach/np.maximum(norm(delta),.001))[:,None]
    result = Rotation.from_euler('ZX',np.column_stack((blur(yaw,1.35),blur(roll,1.05)))).as_matrix()
    xy += (blur(xy,1.1)-xy)*np.clip(lifts[:,None]*32,0,1)
    return xy,lifts,result


class Stepping(Performance):
    continuous = False

    def compression(self):
        return 0

    def spine(self):
        super().spine()
        velocity = np.gradient(blur(self.xy,2.8),axis=0)*30
        acceleration = np.gradient(velocity,axis=0)*30
        tilt = np.column_stack((-acceleration[:,1],acceleration[:,0],np.zeros(FRAMES)))
        tilt = blur(tilt,2.2)*.009*self._dance[:,None]
        tilt *= np.minimum(1,.078/np.maximum(norm(tilt),.001))[:,None]
        for bone,parent,weight in [('上半身',None,.6),('上半身1','上半身',.84),('上半身2','上半身1',1.),
                                   ('首','上半身2',.65),('頭','首',.34)]:
            original = self.world[bone]
            accent = blend(stable(original,3.4),original,1.14)
            target = Rotation.from_rotvec(tilt*weight).as_matrix()@accent
            self.rotation(bone,blend(original,target,self._dance),parent)

    def legs(self):
        super().legs()
        origin = self.test['hips'].copy()
        ankles = np.stack([self.test['ankle'+suffix] for suffix in SIDES],1)
        clearance = np.stack([self.test['clearance'+suffix] for suffix in SIDES],1)
        jump = clearance.min(1)
        states = plan(ankles[:,:,:2],clearance,self.visible,self.xy)
        pelvis = self.world['下半身']
        middle = (self.head('足.L')+self.head('足.R'))*.5
        offsets = np.stack([transform(pelvis,self.head('足'+suffix)-middle) for suffix in SIDES],1)
        lengths = []
        rotations = []
        for side,suffix in enumerate(SIDES):
            upper,knee,foot = [part+suffix for part in ('足','ひざ','足首')]
            length = norm(self.head(knee)-self.head(upper))+norm(self.head(foot)-self.head(knee))
            lengths.append(length)
            original = self.world[foot]
            xy,lift,rotation = strides(ankles[:,side,:2],clearance[:,side],original,
                                       self.visible[:,side],states==side+1,self.xy+offsets[:,side,:2])
            rotation = blend(rotation,original,np.clip(clearance[:,side]*6,0,1))
            if self.continuous:
                rotation = stable(rotation,1.7)
                xy = blur(xy,1.35)
            rotations.append(rotation)
            sole = self.sole*[1-2*side,1,1]-self.head(foot)
            ankles[:,side,:2] = xy
            ankles[:,side,2] = lift-(rotation[:,2]@sole.T).min(1)+.00525
            clearance[:,side] = lift

        common = clearance.min(1)-jump
        clearance -= common[:,None]
        ankles[:,:,2] -= common[:,None]
        if self.continuous:
            travel = norm(np.gradient(ankles[:,:,:2],axis=0))*30
            swing = np.clip((travel-.14)/.52,0,1)
            swing *= np.clip((travel-travel[:,::-1]+.03)/.22,0,1)
            softened = blur(np.maximum(clearance,.032*swing),1.65)
            ankles[:,:,2] += softened-clearance
            ankles[:,:,2] = blur(ankles[:,:,2],.85)
            clearance = softened
        pressure = np.exp(-clearance*42)
        support = (pressure[:,:,None]*(ankles[:,:,:2]-offsets[:,:,:2]-origin[:,None,:2])).sum(1)
        shift = blur((support*.21).clip(-.065,.065),1.9)
        origin[:,:2] += shift
        if self.continuous:
            origin[:,:2] = blur(origin[:,:2],1.8)
        horizontal = ankles[:,:,:2]-origin[:,None,:2]-offsets[:,:,:2]
        reach = np.sqrt((np.array(lengths)*(.977 if self.continuous else .99))**2-norm(horizontal)**2)
        ceiling = (ankles[:,:,2]+reach-offsets[:,:,2]).min(1)
        times = np.arange(FRAMES)
        ceiling = np.minimum.reduce([ceiling[(times+step).clip(0,FRAMES-1)]+.003*step**2 for step in range(-4,5)])
        landing = np.minimum(pressure[:,0],pressure[:,1])
        desired = origin[:,2]-.017*blur(landing,1.4)-.006-self.compression()
        height = np.minimum(ceiling,desired)
        for sigma in (1.9,1.3,.85):
            height = np.minimum(ceiling,blur(height,sigma))
        if self.continuous:
            height = blur(height,1.85)
            depth = np.maximum(0,height-ceiling)
            envelope = blur(depth**2,1.75)
            height -= np.sqrt(envelope*4.4)
        origin[:,2] = height
        self.test['hips'] = origin
        pivot = self.head('下半身')
        self.results['root/p'] = origin-pivot-transform(pelvis,middle-pivot)
        for side,suffix in enumerate(SIDES):
            upper,knee,foot = [part+suffix for part in ('足','ひざ','足首')]
            thigh = self.head(knee)-self.head(upper)
            shin = self.head(foot)-self.head(knee)
            vector = ankles[:,side]-origin-offsets[:,side]
            axis = unit(vector)
            distance = norm(vector)
            assert (distance<lengths[side]).all()
            pole = -pelvis[:,:,1]*.65-rotations[side][:,:,1]*.35
            source = self.pose[:,11+side]-self.pose[:,9+side]
            direction = unit(self.pose[:,13+side]-self.pose[:,9+side])
            bend = source-direction*dot(source,direction)[:,None]
            guided = blur(bend,1.6)+pole*.10
            frame = basis(axis,guided)
            smoothed = stable(frame,2.35 if self.continuous else 1.35)
            frame = aim(smoothed[:,:,0],axis)@smoothed
            along = (distance**2+norm(thigh)**2-norm(shin)**2)/(2*distance)
            angle = np.arccos((along/norm(thigh)).clip(-1,1))
            back = np.arccos(((distance-along)/norm(shin)).clip(-1,1))
            femur = frame@Rotation.from_euler('z',angle[:,None]).as_matrix()@basis(thigh,[0,-1,0]).T
            tibia = frame@Rotation.from_euler('z',-back[:,None]).as_matrix()@basis(shin,[0,-1,0]).T
            self.rotation(upper,femur,'下半身')
            self.rotation(knee,tibia,upper)
            self.rotation(foot,rotations[side],knee)
            self.test['ankle'+suffix] = ankles[:,side]
            self.test['clearance'+suffix] = clearance[:,side]
            self.test['contact'+suffix] = clearance[:,side]<.008
        print('steps',len(runs(states==1)),len(runs(states==2)),flush=True)


def main():
    tracks,measured,valid,cues = reads()
    rigs = json.loads((OUT/'dance_rig.json').read_text(encoding='utf8'))
    weights = visibility()
    result,checks = {},{}
    for actor,(name,rig) in enumerate(rigs.items()):
        solver = Stepping(name,rig,tracks['local'][actor].astype(float),tracks['roots'][actor].astype(float))
        solver.measurements,solver.confidence,solver.cues = measured,valid,cues
        solver.visible = weights[:,actor]
        motion = solver.solve(actor)
        for key,values in motion.items():
            assert np.isfinite(values).all(),key
            if key.endswith('/q'):
                speed = np.degrees(2*np.arccos(np.abs(dot(values[1:],values[:-1])).clip(0,1)))
                if speed.max()>30:
                    print(key,round(float(speed.max()),2),int(speed.argmax())+1)
        result.update(motion)
        checks.update({name+'/'+key:value for key,value in solver.test.items()})
    np.savez_compressed(DEST/'dance_motion.npz',**result)
    np.savez_compressed(DEST/'dance_targets.npz',**checks)


if __name__=='__main__':
    main()
