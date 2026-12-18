import numpy as np
from scipy.spatial.transform import Rotation, Slerp

from dance_track import OUT, FRAMES, FOCAL, norm, unit, blur
from dance_solve import basis, blend, limit, stable, transform, transpose
from dance_v2 import aim, axis_angle, dot
from dance_v4 import TIME, SIDES, window, pulses
from dance_v6 import Reference, CAMERA, CAM_TO_WORLD, project, keyed, main


def tolerance(error, radius):
    return 1 / (1 + (norm(error) / radius)**4)


class Performance(Reference):
    refined = True

    def occlusion_keys(self,key,values):
        if self.actor!=2:
            return values
        if key in ('腕.L/q','ひじ.L/q','手首.L/q','手捩.L/q'):
            first,last = 4797,4810
            ends = Rotation.from_quat(values[[first,last]][:,[1,2,3,0]])
            interpolation = Slerp([first,last],ends)
            segment = interpolation(np.arange(first,last+1)).as_quat()[:,[3,0,1,2]]
            segment *= np.sign(dot(segment,values[first:last+1]))[:,None]
            values[first:last+1] = segment
            weight = window(159.9,160.34,.16)
            values = unit(values+(blur(values,1.43)-values)*weight[:,None])
        if key in ('手首.L/q','手捩.L/q','手首.R/q','手捩.R/q'):
            weight = window(46.29,47.23,.19)
            values = unit(values+(blur(values,2.55)-values)*weight[:,None])
        return values

    def takeoff(self,flight):
        apex = [101.086,101.068,101.113][self.actor]
        height = [.077,.083,.046][self.actor]
        duration = np.sqrt(2*height/9.81)
        jump = blur(np.maximum(0,height-4.905*(TIME-apex)**2),.71)
        flight += window(apex-duration,apex+duration,.12)*(jump/self.scale-flight)
        if self.actor==0:
            flight += window(174.6,174.84,.12)*(blur(np.maximum(0,.062-4.905*(TIME-174.716)**2),.82)/self.scale-flight)
        return flight

    def balance(self):
        if self.actor==2:
            self.xy[:,0] += .074*window(43.52,43.7,.16)/self.scale
            self.xy[:,1] += .107*window(44.29,44.51,.2)/self.scale
        if self.actor==0:
            self.xy[:,0] += (-.052*pulses([96.82],.092)+.059*pulses([97.10],.10))/self.scale

    def spine(self):
        super().spine()
        chest = self.world['上半身2']
        head = self.world['頭']
        focus = np.zeros(FRAMES)
        glance = np.zeros(FRAMES)
        cues = [(6.46,7.91,(1,0,1)),(9.68,10.53,(1,None,1)),(13.23,14.15,(1,None,1)),
                (19.12,19.85,(None,0,0)),(20.38,21.14,(2,2,None)),(21.52,22.21,(1,None,1)),
                (30.79,31.15,(1,None,1)),(31.29,31.59,(2,2,None)),(34.04,34.38,(1,2,1)),
                (79.25,80.32,(2,2,None)),(82.68,83.43,(1,0,1)),(97.88,98.52,(1,0,0)),
                (116.65,117.14,(2,2,None)),(182.98,183.48,(1,0,1))]
        for start,end,actors in cues:
            partner = actors[self.actor]
            if partner is None:
                continue
            direction = self.positions[partner]-self.positions[self.actor]
            relative = transform(transpose(head),np.column_stack([direction,np.zeros(FRAMES)]))
            angle = np.arctan2(relative[:,0],np.maximum(.31,-relative[:,1]))
            weight = window(start,end,.24)
            focus += weight
            glance += weight*blur(angle,2).clip(-1.1,1.1)
        head = head@Rotation.from_euler('z',(.19*glance)[:,None]).as_matrix()
        head = chest@limit(transpose(chest)@head,1.38)
        self.rotation('首',blend(chest,head,.43),'上半身2')
        self.rotation('頭',head,'首')
        self.look = self.look*(1-focus)+np.interp(TIME+.085,TIME,glance)*.225
        self.spark = np.maximum(self.spark,focus*.96)
        self.joy = np.maximum(self.joy,pulses([7.7,19.54,20.93,23.44,31.15+.31*self.actor,83.5,184.46],.28)*.64)

    def step(self,side,path,lift,rotation,air):
        foot = np.column_stack([path,np.full(FRAMES,.14/self.scale)])*self.scale
        error = self.pixels[:,15+side]-project(foot)
        depth = (foot-CAMERA)@CAM_TO_WORLD[:,2]
        weight = self.visible[:,side]*tolerance(error,88)*(1-air)
        correction = blur(error[:,0]*weight*depth/FOCAL/self.scale,1.65)
        path[:,0] += .58*blur(correction,4.6)+.32*np.clip(lift*15,0,1)*(correction-blur(correction,4.6))
        if self.actor==0:
            keys = [(96.49,-.85,-1.46),(96.68,-.757,-1.40),(96.8,-.70,-1.32),
                    (96.87,-.68,-1.21),(96.95,-.68,-.939),(97.02,-.68,-.54),
                    (97.11,-.68,-.15),(97.17,-.64,-.094),(97.31,-.24,-.094),(97.47,.08,-.08)]
            weight = window(96.67,97.33,.17)
            path[:,0] += weight*(keyed(keys)[:,side]-path[:,0])
            pitch = keyed([(96.55,-.16,.06),(96.77,-.09,.15),(96.87,0,.32),
                           (96.97,0,.235),(97.1,0,-.06),(97.16,.19,0),(97.4,0,0)])[:,side]
            current = np.arctan2(rotation[:,2,1],rotation[:,2,2])
            rotation = rotation@Rotation.from_euler('x',((pitch-current)*weight)[:,None]).as_matrix()
        if self.actor==2 and side==1:
            footwork = keyed([(43.32,-.094,-1.12,.05),(43.53,-.49,-1.05,-.18),
                              (43.66,-.49,-1.05,-.17),(43.81,-.09,-.88,.08),
                              (43.99,.325,-.73,.07),(44.12,.31,-.73,.13),
                              (44.33,-.084,-1.36,-.27),(44.46,-.084,-1.36,-.24),
                              (44.65,-.048,-1.13,.02)])
            weight = window(43.46,44.52,.19)
            path += weight[:,None]*(footwork[:,:2]/self.scale-path)
            pitch = np.arctan2(rotation[:,2,1],rotation[:,2,2])
            rotation = rotation@Rotation.from_euler('x',((footwork[:,2]-pitch)*weight)[:,None]).as_matrix()
        return path,lift,rotation

    def footfalls(self,ankles,clearances):
        sequences = [
            [(36.54,37.84,[
                [(36.54,-.76,-.09,0),(36.64,-.76,-.09,0),(36.81,-.66,.39,.112),
                 (37.01,-.48,1.01,0),(37.31,-.48,1.01,0),(37.51,-.46,1.49,.087),
                 (37.71,-.47,1.79,0),(37.86,-.47,1.79,0)],
                [(36.54,-.9,.213,0),(36.98,-.9,.213,0),(37.2,-.85,.7,.105),
                 (37.43,-.7,1.31,0),(37.86,-.7,1.31,0)]])],
            [(114.95,116.84,[
                [(114.95,-1.065,2.19,0),(115.53,-1.065,2.19,0),
                 (115.75,-.71,1.93,.12),(115.98,-.135,1.68,0),(116.23,-.135,1.68,0),
                 (116.37,-.071,1.69,.042),(116.52,-.094,1.72,0),(116.84,-.094,1.72,0)],
                [(114.95,-1.24,1.98,.42),(115.28,-.71,1.81,.225),(115.53,-.36,1.57,0),
                 (115.87,-.36,1.57,0),(116.063,-.11,1.54,.075),(116.24,-.065,1.51,0),
                 (116.51,-.065,1.51,0),(116.73,-.58,1.19,.129),(116.91,-.95,.84,0)]])],
            [(46.62,47.84,[
                [(46.62,-1.07,-.13,0),(46.72,-1.07,-.13,0),(46.92,-.64,.36,.1),
                 (47.128,-.115,.703,0),(47.36,-.115,.703,0),(47.54,.528,.78,.105),
                 (47.74,1.01,.71,0),(47.89,1.01,.71,0)],
                [(46.62,-.71,.31,.083),(46.78,-.42,.71,0),(47.08,-.42,.71,0),
                 (47.264,-.08,.91,.101),(47.44,.384,.77,0),(47.89,.384,.77,0)]]),
             (119.09,120.91,[
                [(119.09,.05,-.69,0),(119.4,.05,-.69,0),(119.58,.06,-.49,.065),
                 (119.735,.06,-.31,0),(119.81,.06,-.31,0),(120.032,.06,.21,.141),
                 (120.27,.065,.66,0),(120.91,.065,.66,0)],
                [(119.09,-.08,-.41,0),(119.684,-.08,-.41,0),(119.797,-.08,-.34,.054),
                 (119.89,-.08,-.198,0),(120.2,-.08,-.198,0),(120.41,-.07,.02,.061),
                 (120.66,-.05,.27,0),(120.91,-.05,.27,0)]])]
        ]
        for start,end,steps in sequences[self.actor]:
            weight = window(start,end,.19)
            for side,keys in enumerate(steps):
                path = blur(keyed(keys),.94)/self.scale
                ankles[:,side,:2] += (path[:,:2]-ankles[:,side,:2])*weight[:,None]
                clearances[:,side] += (path[:,2]-clearances[:,side])*weight
        pickups = [
            [],
            [(0,[(13.99,.064,-.967,0),(14.34,.064,-.967,0),(14.46,.12,-1.054,.055),
                 (14.579,.173,-1.167,0),(15.11,.173,-1.167,0)]),
             (1,[(110.01,-1.106,1.92,0),(110.17,-1.106,1.92,0),(110.298,-1.218,1.983,.058),
                 (110.437,-1.331,2.02,0),(111.05,-1.331,2.02,0)]),
             (0,[(164.82,-.097,.506,0),(165.086,-.097,.506,0),(165.262,.037,.585,.089),
                 (165.433,.148,.64,0),(165.95,.148,.64,0)])],
            [(0,[(132.105,-.842,1.016,0),(132.346,-.842,1.016,0),(132.436,-.91,1.142,.055),
                 (132.532,-.979,1.291,0),(132.685,-.979,1.291,0),(132.866,-.824,1.67,.121)])]
        ]
        for side,keys in pickups[self.actor]:
            weight = window(keys[0][0],keys[-1][0],.133)
            path = blur(keyed(keys),.72)/self.scale
            ankles[:,side,:2] += (path[:,:2]-ankles[:,side,:2])*weight[:,None]
            clearances[:,side] += (path[:,2]-clearances[:,side])*weight

    def landing(self,clearances,ankles):
        self.footfalls(ankles,clearances)
        if self.actor==2:
            lift = keyed([(43.29,.095),(43.53,0),(43.66,0),(43.85,.064),(43.97,0),
                          (44.06,0),(44.19,.044),(44.32,0),(44.54,0),(44.72,.049)])[:,0]
            clearances[:,1] += (lift-clearances[:,1])*window(43.48,44.55,.19)
        if self.actor==0:
            lift = keyed([(96.48,.056,0),(96.65,.042,0),(96.78,0,.007),(96.92,0,.065),
                          (96.968,0,.07),(97.14,0,0),(97.19,.029,0),(97.27,.077,0),(97.41,0,0)])
            clearances += (lift-clearances)*window(96.62,97.35,.18)[:,None]
        return blur(clearances,.76)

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
        drift = blur(miss,10)
        rhythm = miss-drift
        impulse = rhythm-blur(rhythm,2.5)
        correction = .12*np.tanh((rhythm+.79*impulse)/.12)+.035*np.tanh(drift/.069)
        return blur(correction*self.trust,1.08)*(1-self.bow)*window(4.4,185.6,.42)

    def weight_shift(self,provisional,response,air,settle):
        desired = provisional+(response*1.19+.009/self.scale)*(1-air)-settle
        if self.actor==2:
            desired += (.062*window(43.51,43.71,.15)+.058*window(44.29,44.53,.17))/self.scale
            desired += (.038*window(79.35,79.56,.14)+.03*window(80.04,80.55,.18)+.046*window(81.56,81.78,.14))/self.scale
        desired += (.027*window(19.23,19.82,.18)+.034*window(20.49,22.26,.25)+.033*window(46.02,47.29,.3))/self.scale
        desired += (.019*window(22.97,24.02,.23)+.016*window(34.68,35.7,.28))/self.scale
        if self.actor==0:
            height = keyed([(96.49,.988),(96.69,.976),(96.8,.945),(96.94,.891),
                            (97.05,.888),(97.18,.921),(97.34,.932),(97.52,.948)])[:,0]
            desired += window(96.64,97.37,.15)*(height-desired)
        return desired

    def suspension(self,desired,ceiling,height,air,feet,lengths):
        bounded = ceiling-.008*np.logaddexp(0,(ceiling-desired)/.008)
        smoothed = blur(bounded,1.24)
        excess = np.maximum(smoothed-ceiling,0)
        smoothed -= np.sqrt(blur(excess**2,1.35)*3.6)
        result = height+(smoothed-height)*(.78*(1-air))
        horizontal = norm(feet[:,:,:2]-self.xy[:,None])**2
        for iteration in range(4):
            vertical = result[:,None]-feet[:,:,2]
            reach = np.sqrt(horizontal+vertical**2)
            bend = 2*np.arccos((reach/lengths).clip(0,1))
            mean = blur(bend,1.23)
            variation = np.maximum(0,mean-bend-.014)
            reduction = variation*np.sin(bend*.5)*np.array(lengths)*.5
            result -= blur(reduction.max(1),.7)*.93
        return result+(blur(result,1.17)-result)*window(96.58,97.42,.19)

    def fit_arm(self,side,first,second):
        suffix = SIDES[side]
        start = self.start(suffix)*self.scale
        lengths = np.array([norm(part)*self.scale for part in self.segments(suffix)[:2]])
        vectors = np.stack([first,second],1)*lengths[None,:,None]
        observed = self.pixels[:,[7+side,9+side]]
        initial = project(start[:,None]+vectors.cumsum(1))
        confidence = np.clip((self.scores[:,[7+side,9+side]]-.32)/.35,0,1)
        confidence *= tolerance(initial-observed,79)*self.trust[:,None]
        confidence = blur(confidence,1.6)
        desired = initial+(observed-initial)*confidence[:,:,None]
        desired += .62*(desired-blur(desired,1.75))*confidence[:,:,None]
        correction = np.zeros_like(vectors)
        reference = dot(first,second)
        for iteration in range(8):
            current = unit(vectors+correction)*lengths[None,:,None]
            joints = start[:,None]+current.cumsum(1)
            camera = (joints-CAMERA)@CAM_TO_WORLD
            error = (desired-project(joints))*camera[:,:,2:]/FOCAL
            depth = -dot(error,camera[:,:,:2])/camera[:,:,2]
            shift = np.concatenate([error,depth[:,:,None]],2)@CAM_TO_WORLD.T
            shift[:,0] = .54*shift[:,0]+.53*shift[:,1]
            direction = unit(current)
            bend = dot(direction[:,0],direction[:,1])-reference
            shift -= .042*bend[:,None,None]*direction[:,::-1]
            shift -= .11*(current-vectors)
            correction = current-vectors+.61*shift
            correction = blur(correction,.81)
            correction *= np.minimum(1,.103/np.maximum(.001,norm(correction)))[:,:,None]
        fitted = unit(vectors+correction)
        return fitted[:,0],fitted[:,1]

    def heart_pose(self,side,forearm,rest_fore,amount):
        suffix = SIDES[side]
        sign = 1-2*side
        upper,lower,palm = self.segments(suffix)
        start = self.start(suffix)
        chest = self.world['上半身2']
        center = start-transform(self.world['肩'+suffix],self.head('腕'+suffix)-self.head('肩'+suffix))
        center += transform(chest,(self.head('腕.L')+self.head('腕.R'))*.5-self.head('肩'+suffix))
        goal = center+transform(chest,[sign*.102,-.236,.001])/self.scale
        delta = goal-start
        axis = unit(delta)
        pole = transform(chest,[sign*.92,.02,-.65])
        plane = unit(pole-axis*dot(axis,pole)[:,None])
        along = (norm(delta)**2+norm(upper)**2-norm(lower)**2)/(2*norm(delta))
        first = axis*along[:,None]+plane*np.sqrt(np.maximum(0,norm(upper)**2-along**2))[:,None]
        second = delta-first
        for bone,parent,rest,vector in [('腕','肩',upper,first),('ひじ','腕',lower,second)]:
            frame = basis(vector,np.cross(np.cross(first,second),vector))@basis(rest,[0,-1,0]).T
            self.rotation(bone+suffix,blend(self.world[bone+suffix],frame,amount),parent+suffix)
        return self.world['ひじ'+suffix]

    def gesture(self,side):
        sign = 1-2*side
        suffix = SIDES[side]
        palm = self.segments(suffix)[2]
        rest = basis(palm,self.head('人指１'+suffix)-self.head('小指１'+suffix))
        wrist = '手首'+suffix
        parent = '手捩'+suffix
        twisted = self.world[parent]
        gesture = self.world[wrist]
        for start,stop,vector,amount in [
            (100.72,101.49,[sign,-.17,-.04],.93),
            (45.63,47.21,[sign,-.14,.17],.37),
            (96.54,97.35,[sign,-.29,.29],.43)]:
            direction = np.tile(unit(np.asarray(vector)),(FRAMES,1))
            target = aim(transform(gesture,unit(palm)),direction)@gesture
            gesture = blend(gesture,target,window(start,stop,.19)*amount)
        if self.actor==1:
            for start,stop,actor,active in [(19.23,19.75,0,1),(20.61,21.04,2,0)]:
                delta = self.positions[actor]-self.positions[self.actor]
                delta = np.column_stack([delta[:,0],delta[:,1]*.41,np.full(FRAMES,.43 if side==active else .06)])
                target = aim(transform(gesture,unit(palm)),unit(delta))@gesture
                gesture = blend(gesture,target,window(start,stop,.16)*.88)
        if self.actor!=1:
            inward = 1-self.actor
            high = side==0 if self.actor==0 else side==1
            direction = unit(np.array([inward,-.17,.32 if high else -.42]))
            target = aim(transform(gesture,unit(palm)),np.tile(direction,(FRAMES,1)))@gesture
            gesture = blend(gesture,target,window(21.75,22.23,.22)*.88)
        if self.actor==2:
            sweep = keyed([(79.9,.3,-1,.15),(80.12,.65,-.88,.18),(80.28,.78,-.66,.09),
                           (80.5,.75,-.52,.3),(80.7,.37,-.31,.73)])
            sweep[:,0] *= sign
            normal = np.tile([0.,0.,1.],(FRAMES,1))
            target = basis(sweep,sign*np.cross(normal,sweep))@rest.T
            gesture = blend(gesture,target,window(80.08,80.49,.2)*.91)
            for digit,finger in enumerate('人中薬小'):
                bone = finger+'指１'+suffix
                fan = axis_angle(rest[:,2],np.full(FRAMES,[.27,.062,-.148,-.35][digit]))
                self.rotation(bone,blend(self.world[bone],fan,window(80.11,80.46,.16)))
        self.rotation(wrist,twisted@limit(transpose(twisted)@gesture,1.39),parent)

    def arm(self,side):
        super().arm(side)
        self.gesture(side)
        if self.actor!=1:
            return
        sign = 1-2*side
        suffix = SIDES[side]
        palm = self.segments(suffix)[2]
        rest = basis(palm,self.head('人指１'+suffix)-self.head('小指１'+suffix))
        heart = window(22.96,24.03,.21)
        target = self.world['上半身2']@basis([-sign*.62,0,.785],[-sign*.785,0,-.62])@rest.T
        wrist = '手首'+suffix
        self.rotation(wrist,blend(self.world[wrist],target,heart),'手捩'+suffix)
        for digit,finger in enumerate('人中薬小'):
            for number,bend in zip('１２３',[.17,.64,.42]):
                bone = finger+'指'+number+suffix
                curl = axis_angle(-sign*rest[:,1],np.full(FRAMES,bend+digit*.086))
                if number=='１':
                    curl = axis_angle(rest[:,2],np.full(FRAMES,.69-digit*.045))@curl
                self.rotation(bone,blend(self.world[bone],curl,heart))

    def grasp(self,suffix,sign,weight):
        palm = self.segments(suffix)[2]
        rest = basis(palm,self.head('人指１'+suffix)-self.head('小指１'+suffix))
        wrist = '手首'+suffix
        twist = '手捩'+suffix
        forward = transform(self.world[wrist],unit(palm))
        facing = np.tile([.13,sign,-.14],(FRAMES,1))
        target = basis(forward,sign*np.cross(facing,forward))@rest.T
        relative = transpose(self.world[wrist])@target
        angle = Rotation.from_matrix(relative).as_rotvec()@unit(palm)
        for start,end in [(34,37),(183,192)]:
            active = (TIME>=start)&(TIME<=end)
            curve = np.unwrap(angle[active])
            angle[active] = curve-2*np.pi*np.round(np.median(curve)/(2*np.pi))
        roll = blur(angle.clip(-2.28,2.28)*weight,1.32)
        self.rotation(twist,self.world[twist]@axis_angle(unit(self.segments(suffix)[1]),roll*.72),'ひじ'+suffix)
        self.rotation(wrist,self.world[wrist]@axis_angle(unit(palm),roll),twist)
        for digit,finger in enumerate('人中薬小'):
            for number,bend in zip('１２３',[.22,.94,.61]):
                bone = finger+'指'+number+suffix
                curl = axis_angle(-sign*rest[:,1],np.full(FRAMES,bend+digit*.058))
                self.rotation(bone,blend(self.world[bone],curl,weight))
        for number,bend,splay in [('０',.22,.06),('１',.21,-.21),('２',.43,0)]:
            bone = '親指'+number+suffix
            pose = axis_angle(-sign*rest[:,1],np.full(FRAMES,bend))@axis_angle(rest[:,2],np.full(FRAMES,splay))
            self.rotation(bone,blend(self.world[bone],pose,weight))


if __name__=='__main__':
    main(Performance,OUT/'第七版')
