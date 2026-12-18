import json
import numpy as np
from scipy.spatial.transform import Rotation
from dance_body_v2 import Expressive
from dance_solve import basis, blend, stable, transform, transpose, limit
from dance_track import BASE, OUT, FRAMES, FOCAL, norm, unit, blur, median, expand, fill

DEST = OUT / '第二版'
TIME = np.arange(FRAMES)+1
SHAPES = {'fist':[.95,.99,1,1,.97], 'open':[.05,.02,.03,.055,.08],
          'point':[.1,.02,.92,.96,.97], 'v':[.65,.01,.02,.98,.98],
          'heart':[.10,.32,.40,.45,.48], 'relax':[.34,.23,.28,.33,.38]}


def dot(first,second):
    return (first*second).sum(-1)


def axis_angle(axis, angle):
    return Rotation.from_rotvec(np.asarray(axis)*np.asarray(angle)[:,None]).as_matrix()


def aim(previous, direction):
    cross = np.cross(previous,direction)
    return axis_angle(unit(cross),np.arctan2(norm(cross),dot(previous,direction)))


def reads():
    tracks = np.load(OUT/'dance_tracks.npz')
    body = np.load(BASE/'pose'/'mhr70.npy')[np.arange(1908)[:,None],tracks['lookup']]
    with np.load(BASE/'pose'/'hands_sam3d.npz') as capture:
        assert capture['count']==1908
        measured = capture['points'].astype(float)
        pixels = capture['pixels']
    wrist = body[:,:,[62,41]]
    error = norm(pixels[:,:,:,-1]-wrist[...,:2]*FOCAL/wrist[...,2:]-[960,540])
    valid = (error<49)&(~tracks['interpolated'].T[:,:,None])&(tracks['lookup'][:,:,None]>=0)
    measured = measured @ Rotation.from_euler('x',-86.4,degrees=True).as_matrix().T
    print('hand observations',valid.sum(),valid.size,flush=True)
    return tracks,measured,valid,json.loads((OUT/'hand_cues.json').read_text(encoding='utf8'))


class Performance(Expressive):
    def legs(self):
        super().legs()
        ankle = np.stack([self.test['ankle'+side] for side in ['.L','.R']],axis=1)
        clearance = np.stack([self.test['clearance'+side] for side in ['.L','.R']],axis=1)
        pressure = np.exp(-clearance*44.)
        support = (ankle[:,:,:2]*pressure[:,:,None]).sum(1)/np.maximum(pressure.sum(1)[:,None],.001)
        origin = self.test['hips']
        delta = (support-origin[:,:2])*.14*pressure.max(1)[:,None]
        delta = blur(delta.clip(-.033,.033),2.6)
        accel = np.gradient(np.gradient(blur(origin,2.4),axis=0),axis=0)*900
        impulse = np.maximum(0,-np.gradient(clearance,axis=0)*30)*pressure
        drive = np.column_stack((delta,-.011*impulse.sum(1))) - accel.clip(-6,6)*[.0012,.0012,.0015]
        spring = np.zeros_like(drive)
        velocity = np.zeros(3)
        for index in range(1,FRAMES):
            current = spring[index-1].copy()
            for step in range(4):
                velocity += ((drive[index]-current)*380-velocity*27)/120
                current += velocity/120
            spring[index] = current
        pelvis = self.world['下半身']
        middle = (self.head('足.L')+self.head('足.R'))*.5
        limits = []
        for side,suffix in enumerate(('.L','.R')):
            upper,knee,foot = [part+suffix for part in ('足','ひざ','足首')]
            length = norm(self.head(knee)-self.head(upper))+norm(self.head(foot)-self.head(knee))
            gap = ankle[:,side]-origin-transform(pelvis,self.head(upper)-middle)
            reach = np.sqrt(np.maximum(0,(length*.999)**2-norm(gap[:,:2]-spring[:,:2])**2))
            limits.append(gap[:,2]+reach)
        spring[:,2] = np.minimum(spring[:,2],np.minimum(*limits))
        spring *= self._dance[:,None]
        self.results['root/p'] += spring
        for side,suffix in enumerate(('.L','.R')):
            upper,knee,foot = [part+suffix for part in ('足','ひざ','足首')]
            start = origin+transform(pelvis,self.head(upper)-middle)
            thigh = transform(self.world[upper],self.head(knee)-self.head(upper))
            shin = transform(self.world[knee],self.head(foot)-self.head(knee))
            axis = unit(ankle[:,side]-start)
            pole = unit(thigh-axis*dot(thigh,axis)[:,None])
            gap = ankle[:,side]-start-spring
            direction = unit(gap)
            pole = unit(pole-direction*dot(pole,direction)[:,None])
            along = (norm(gap)**2+norm(thigh)**2-norm(shin)**2)/(2*norm(gap))
            new = direction*along[:,None]+pole*np.sqrt(np.maximum(0,norm(thigh)**2-along**2))[:,None]
            self.rotation(upper,aim(unit(thigh),unit(new))@self.world[upper],'下半身')
            self.rotation(knee,aim(unit(shin),unit(gap-new))@self.world[knee],upper)
            self.rotation(foot,self.world[foot],knee)
        self.test['hips'] = origin+spring

    def heart_pose(self,side,forearm,rest_fore,amount):
        suffix = ('.L','.R')[side]
        sign = 1-2*side
        shoulder,arm,elbow = [part+suffix for part in ('肩','腕','ひじ')]
        start = self.results['root/p'] + self.head('上半身')
        chain = ['上半身','上半身1','上半身2',shoulder,arm]
        for parent,child in zip(chain,chain[1:]):
            start += transform(self.world[parent],self.head(child)-self.head(parent))
            if child=='上半身2':
                chest = start.copy()
        scale = norm(self.head('中指１'+suffix)-self.head('手首'+suffix))/.072
        target = chest + transform(self.world['上半身2'],[sign*.108*scale,-.245*scale,.078*scale])
        vector = target-start
        axis = unit(vector)
        pole = transform(self.world['上半身2'],[sign*.85,.1,-.68])
        pole = unit(pole-axis*dot(axis,pole)[:,None])
        upper = transform(self.world[arm],self.head(elbow)-self.head(arm))
        along = (norm(vector)**2 + norm(upper)**2-norm(rest_fore)**2)/(2*norm(vector))
        first = along[:,None]*axis+np.sqrt(np.maximum(0,norm(upper)**2-along**2))[:,None]*pole
        second = vector-first
        self.rotation(arm,blend(self.world[arm],aim(unit(upper),unit(first))@self.world[arm],amount),shoulder)
        target_fore = aim(unit(transform(forearm,rest_fore)),unit(second))@forearm
        forearm = blend(forearm,target_fore,amount)
        self.rotation(elbow,forearm,arm)
        return forearm

    def hands(self,side,forearm,rest_fore):
        suffix = ('.L','.R')[side]
        sign = 1-2*side
        wrist = '手首'+suffix
        hand = (62,41)[side]
        points = self.measurements[:,self.actor,side]
        valid = self.confidence[:,self.actor,side]
        front = unit(points[:,11])
        radial = unit(points[:,7]-points[:,19])
        normal = unit(np.cross(front,radial))*sign
        radial = unit(np.cross(normal,front))*sign
        def signal(values, sigma=1.05):
            return expand(fill(values,~valid),sigma)
        shape = np.zeros((FRAMES,5))
        spread = np.zeros((FRAMES,5))
        for digit in range(5):
            base = 3+4*digit
            proximal = unit(points[:,base-1]-points[:,base])
            distal = unit(points[:,base-3]-points[:,base-2])
            flex = np.arctan2(dot(proximal,normal),dot(proximal,front))
            curl = np.arccos(dot(proximal,distal).clip(-1,1))
            bound = (.34*flex+.66*curl)/1.55 if digit else .5*curl+.6*dot(proximal,normal)
            shape[:,digit] = signal(bound.clip(0,1.05),1.25)
            spread[:,digit] = signal(np.arctan2(dot(proximal,radial),dot(proximal,front)).clip(-.42,.82))
        shape = np.clip((shape-.12)*1.42+.07,0,1)
        shape = .62*shape+.38*median(shape,5)
        heart = np.zeros(FRAMES)
        strong = np.zeros(FRAMES)
        for cue in self.cues:
            if cue['actor']!=self.actor or cue['side']!=side:
                continue
            name = cue['gesture']
            mask = blur(((TIME>=cue['begin']) & (TIME<=cue['end'])).astype(float),1.3)
            weight = mask[:,None]*(.95 if name!='relax' else .68)
            shape += weight*(SHAPES[name]-shape)
            strong = np.maximum(strong,mask)
            if name=='heart':
                heart = np.maximum(heart,blur(mask,1.3))
        if heart.max()>.1:
            forearm = self.heart_pose(side,forearm,rest_fore,heart)
        rest = basis(self.head('中指１'+suffix)-self.head(wrist),self.head('人指１'+suffix)-self.head('小指１'+suffix))
        coarse = basis(self.pose[:,hand-9]-self.pose[:,hand], self.pose[:,hand-13]-self.pose[:,hand-1])
        sampled = basis(unit(signal(front)),unit(signal(radial)))
        diff = Rotation.from_matrix(transpose(coarse)@sampled).magnitude()
        weight = .88-.76*np.clip((diff-.68)/1.10,0,1)
        weight *= expand(valid.astype(float),1.4)
        palm = stable(blend(coarse,sampled,blur(weight,1.1))@rest.T,1.18)
        joint = transpose(forearm)@palm
        roll_axis = unit(rest_fore)
        quat = Rotation.from_matrix(joint).as_quat()
        angle = 2*np.arctan2(quat[:,:3]@roll_axis,quat[:,3])
        angle = np.arctan2(np.sin(angle),np.cos(angle))
        twist = blur(median(angle,5).clip(-1.78,1.78),1.65)
        twisted = forearm@axis_angle(roll_axis,twist)
        self.rotation('手捩'+suffix,twisted,'ひじ'+suffix)
        local = stable(limit(transpose(twisted)@palm,1.04),1.15)
        speed = Rotation.from_matrix(transpose(local[:-1])@local[1:]).magnitude()
        rapid = np.clip(blur(np.r_[0,speed],1.7)*5-.53,0,1)
        local = blend(local,stable(local,2.15),rapid)
        wrist_world = twisted@local
        heart_world = self.world['上半身2']@basis([-sign*.84,0,.54],[-sign*.54,0,-.84])@rest.T
        wrist_world = blend(wrist_world,heart_world,heart)
        self.rotation(wrist,wrist_world,'手捩'+suffix)
        flex_axis = -sign*rest[:,1]
        for digit,name in enumerate('人中薬小',1):
            amount = shape[:,digit]
            fan = [.20,.035,-.098,-.255][digit-1]
            fan = ((1-strong)*.45*spread[:,digit]+(.55+.45*strong)*fan)*(1-.88*amount)
            fan *= 1-heart*.92
            for number,maximum,neutral in zip('１２３',[1.22,1.54,.93],[.025,.035,.018]):
                magn = neutral+amount*maximum
                rotation = axis_angle(flex_axis,magn)
                if number=='１':
                    rotation = axis_angle(rest[:,2],fan)@rotation
                self.rotation(name+'指'+number+suffix,rotation)
        thumb = shape[:,0]
        across = (.72*thumb-.14+(spread[:,0]-.44)*-.28*(1-strong))
        self.rotation('親指０'+suffix,axis_angle(flex_axis,.09+.60*thumb)@axis_angle(rest[:,2],-across))
        self.rotation('親指１'+suffix,axis_angle(rest[:,2],-.35*thumb+.20*(1-thumb)))
        self.rotation('親指２'+suffix,axis_angle(flex_axis,.06+.65*thumb))
        self.test['digits'+suffix] = shape


def main():
    DEST.mkdir(exist_ok=True)
    tracks,measured,valid,cues = reads()
    rigs = json.loads((OUT/'dance_rig.json').read_text(encoding='utf8'))
    result,checks = {},{}
    for actor,(name,rig) in enumerate(rigs.items()):
        solver = Performance(name,rig,tracks['local'][actor].astype(float),tracks['roots'][actor].astype(float))
        solver.measurements,solver.confidence,solver.cues = measured,valid,cues
        motion = solver.solve(actor)
        for key,values in motion.items():
            assert np.isfinite(values).all(),key
            if key.endswith('/q'):
                speed = np.degrees(2*np.arccos(np.abs(dot(values[1:],values[:-1])).clip(0,1)))
                if speed.max()>31:
                    print(key,round(float(speed.max()),2),int(speed.argmax())+1)
        result.update(motion)
        checks.update({name+'/'+key:value for key,value in solver.test.items()})
        print(name,len(motion),'tracks',flush=True)
    np.savez_compressed(DEST/'dance_motion.npz',**result)
    np.savez_compressed(DEST/'dance_targets.npz',**checks)


if __name__=='__main__':
    main()
