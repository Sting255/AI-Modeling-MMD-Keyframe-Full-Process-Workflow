import numpy as np
from scipy.spatial.transform import Rotation
from dance_track import OUT, blur, median, norm, unit
from dance_solve import transform, basis
from dance_v2 import dot
from dance_v4 import window
from dance_v6 import project
from dance_v9 import fair, plant, read
from dance_v11 import build
from dance_v12 import Leap
import arms_v12
import hands_v13


previous = read(OUT/'第十二版'/'dance_targets.npz')


def refine(performer,index,side):
    arms_v12.refine(performer,index,side)
    hands_v13.refine(performer,index,side)


class Steps(Leap):
    reach_radius = 65
    reach_filter = 2.4
    arm_filter = 3.2

    def flight_height(self,height,ceiling,legs):
        height = super().flight_height(height,ceiling,legs)
        height += self.kicks*(fair(height[:,None],3.8)[:,0]-height)
        height -= self.kicks*np.maximum(0,height-ceiling)
        upper,knee,foot,thigh,shin,ankle,rotation,offset = legs[1]
        hip = self.origin+offset
        hip[:,2] = height+offset[:,2]
        vector = ankle-hip
        length = norm(thigh)+norm(shin)
        extension = np.sqrt(np.maximum(.001,(.975*length)**2-vector[:,0]**2-vector[:,2]**2))
        strength = self.stretch*np.clip(-vector[:,1]*self.scale/.17,0,1)
        change = np.clip(-extension-vector[:,1],-.16/self.scale,0)*strength
        change = fair(change[:,None],1.7)[:,0]
        ankle[:,1] += np.clip(change,np.minimum(-extension-vector[:,1],0),0)
        vector = ankle-hip
        cosine = (norm(vector)**2-norm(thigh)**2-norm(shin)**2)/(2*norm(thigh)*norm(shin))
        angle = np.arccos(cosine.clip(-1,1))
        smooth = fair(angle[:,None],2.5)[:,0]
        projected = norm(thigh)**2+norm(shin)**2+2*norm(thigh)*norm(shin)*np.cos(smooth)
        rise = -vector[:,2]-np.sqrt(np.maximum(.001,projected-norm(vector[:,:2])**2))
        lift = self.tests[self.prefix+'clearance.R']
        rise = np.clip(rise,-.035,.035)*self.kicks*np.clip((lift*self.scale-.022)/.028,0,1)
        rise = np.maximum(rise,np.minimum(0,lift*-.85+.022/self.scale))
        ankle[:,2] += rise
        lift += rise
        return height

    def depth_fit(self,ankle,side,index,weight):
        upper,knee,foot = [name+side for name in ('足','ひざ','足首')]
        center = (self.head('足.L')+self.head('足.R'))*.5
        hip = self.origin+transform(self.after['下半身'],self.head(upper)-center)
        thigh = self.head(knee)-self.head(upper)
        shin = self.head(foot)-self.head(knee)
        first = transform(self.before[upper],thigh)
        axis = unit(first+transform(self.before[knee],shin))
        pole = blur(unit(first-axis*dot(axis,first)[:,None]),.64)
        target = blur(self.pixels[:,13+index],.7)
        length = norm(thigh)+norm(shin)

        def predict(vector):
            distance = norm(vector)
            along = (distance**2+norm(thigh)**2-norm(shin)**2)/(2*distance)
            height = np.sqrt(np.maximum(.001,norm(thigh)**2-along**2))
            frame = basis(vector,pole)
            return project((hip+frame[:,:,0]*along[:,None]+frame[:,:,1]*height[:,None])*self.scale)

        initial = ankle[:,1].copy()
        for iteration in range(4):
            vector = ankle-hip
            estimate = predict(vector)
            tangent = (predict(vector+[0,.006,0])-estimate)/.006
            residual = target-estimate
            delta = dot(tangent,residual)/(dot(tangent,tangent)+(105*self.scale)**2)
            delta = np.clip(delta,-.09,.09)*self.trust[:,13+index]
            margin = np.sqrt(np.maximum(.001,(length*.976)**2-vector[:,0]**2-vector[:,2]**2))
            desired = hip[:,1]+np.clip(vector[:,1]+delta,-margin,margin)
            change = np.clip(desired-initial,-.28/self.scale,.28/self.scale)
            ankle[:,1] = initial+fair((change*weight)[:,None],4)[:,0]

    def shoe(self,side,index):
        ankle,rotation = super().shoe(side,index)
        original = ankle.copy()
        profile = self.sole*[1-2*index,1,1]-self.head('足首'+side)
        lift = self.tests[self.prefix+'clearance'+side]*self.scale
        source = self.pixels[:,15+index]
        error = source-project(ankle*self.scale)
        active = self.active*(1-self.air-self.small)
        kicks = window(49.14,52.53)+window(61.51,64.95)+window(147.64,151.15)
        self.kicks = kicks
        fast = window(43.12,44.43)+window(46.61,46.97)+kicks
        close = window(58.44,59.45)+window(71.37,72.44)+window(157.03,158.22)
        focus = fast+close
        trust = np.clip(self.trust[:,15+index]*1.48,0,1)
        trust *= 1/(1+(norm(error)/(105+focus*124))**6)
        speed = abs(np.gradient(blur(source[:,0],1.03)))
        moving = np.clip((blur(speed,1.26)-2.9)/8,0,1)
        free = np.clip(lift/.048,0,1)
        amount = active*trust*(.28+.68*np.maximum.reduce([moving,free,focus])+.055*focus)
        offset = median(error[:,0],3)*self.depth*amount
        ankle[:,0] += fair(offset[:,None],1.45)[:,0]
        baseline = blur(median(error[:,1],7)*(1-free),13)/np.maximum(.23,blur(1-free,13))
        baseline = np.clip(baseline,0,29)
        vertical = (baseline-error[:,1])*self.depth*self.scale
        vertical = fair((vertical*amount*free)[:,None],1.65)[:,0]
        vertical = np.maximum(vertical,-np.maximum(0,lift-.055))
        lift += blur(vertical, .78)*np.clip(lift/.052,0,1)
        release = blur(np.clip((speed-4)/9,0,1)*trust*active,1.15)
        other = previous[self.prefix+'clearance'+('.L' if index else '.R')]*self.scale
        grounded = np.clip(1-other/.019,0,1)
        lift = np.maximum(lift,release*(.029+.018*close)*grounded)
        kick = fast*free*trust*active
        straight = np.clip((source[:,1]-self.pixels[:,13+index,1]-80)/62,0,1)
        pitch = np.arctan2(rotation[:,2,1],rotation[:,2,2])
        change = blur(kick*(.21-.44*straight-pitch),1.18)
        if index==1:
            shin = source[:,0]-self.pixels[:,14,0]
            self.stretch = blur(np.clip((shin+16)/64,0,1)*kicks*trust*free,1.08)
            change -= .23*self.stretch
        rotation = rotation@Rotation.from_euler('x',change[:,None]).as_matrix()
        ankle[:,2] = .00525+lift/self.scale-(rotation[:,2]@profile.T).min(1)
        swing = np.clip((lift-.045)/.104,0,1)
        self.depth_fit(ankle,side,index,active*trust*swing*(.35+.6*kicks))
        change = ankle[:,:2]-original[:,:2]
        ankle[:,:2] = original[:,:2]+fair(change,.86)
        for iteration in range(7):
            plant(ankle,rotation,profile,self.scale)
        if self.actor<2:
            risk = [window(160.57,161.23,.48),window(164.37,165.78,.48)][self.actor]
            ankle += risk[:,None]*(original-ankle)
            lift += risk*(previous[self.prefix+'clearance'+side]*self.scale-lift)
        self.tests[self.prefix+'ankle'+side] = ankle
        self.tests[self.prefix+'clearance'+side] = lift/self.scale
        self.tests[self.prefix+'contact'+side] = lift<.008
        return ankle,rotation


if __name__=='__main__':
    build(Steps,OUT/'第十三版',refine)
