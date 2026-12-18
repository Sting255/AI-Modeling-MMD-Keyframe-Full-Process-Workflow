import sys
import numpy as np
from scipy.spatial.transform import Rotation
from dance_track import OUT, blur, norm, unit, median
from dance_solve import transform
from dance_v2 import dot
from dance_v4 import TIME, SIDES, window
from dance_v6 import project
from dance_v9 import plant, fair, read
from dance_v10 import pulse, envelope
from dance_v11 import Concert, build


destination = OUT/'第十二版'
base = read(OUT/'第十一版'/'dance_targets.npz')


def flight(time,radius):
    return blur(np.maximum(0,4.905*(radius**2-time**2)),.59)


class Leap(Concert):
    def legs(self):
        self.step = TIME-self.apex
        self.radius = [.183,.191,.17][self.actor]
        self.jump = window(self.apex-.19,self.apex+.19,.158)
        self.unison = window(self.sync-.12,self.sync+.12,.15)
        self.rebounds = window(55.41,57.37)+window(67.72,69.89)+window(141.46,143.83)+window(154.1,156.1)
        self.walk = np.zeros_like(TIME)
        for instant in [[33.93,46.10,47.57,96.70],[13.78,22.67,34.38,98.07,110.30],[36.83,81.98,115.33]][self.actor]:
            self.walk += window(instant-.15,instant+.15,.15)
        self.walk *= 1-self.guard
        self.support = np.stack([base[self.prefix+'clearance'+side] for side in SIDES],1)*self.scale
        self.weight = self.support.min(1)
        self.origin[:,2] -= .49*blur(self.weight*self.walk,1.2)/self.scale
        height = self.origin[:,2]*self.scale
        for instant,radius,peak,amount in [
            (self.apex,self.radius,[1.183,1.196,1.185][self.actor],self.jump),
            (self.sync,[.122,.125,.109][self.actor],[1.116,1.13,1.12][self.actor],self.unison)]:
            time = TIME-instant
            parabola = peak-4.905*time**2
            approach = np.abs(time)-radius
            landing = np.maximum(approach,0)
            parabola += (6.1+radius*37)*landing**2
            parabola -= .017*pulse(instant+radius+.092,.066)
            height += amount*(parabola-height)
        height -= .027*pulse(self.apex-self.radius-.106,.072)
        height -= .024*pulse(self.apex+self.radius+.109,.072)
        self.intent = height/self.scale
        self.origin[:,2] = self.intent
        super().legs()
        for index,side in enumerate(SIDES):
            self.knee(index,side)

    def flight_height(self,height,ceiling,legs):
        weight = window(self.apex-.126,self.apex+.126,.13)+self.unison*.6
        target = self.intent-np.maximum(self.intent-ceiling,0)
        height += weight*(blur(target,.79)-height)
        for iteration in range(5):
            adjustments = []
            for upper,knee,foot,thigh,shin,ankle,rotation,offset in legs:
                vector = ankle-self.origin-offset
                cosine = (norm(vector)**2-norm(thigh)**2-norm(shin)**2)/(2*norm(thigh)*norm(shin))
                bend = np.arccos(cosine.clip(-1,1))
                curved = fair(bend[:,None],2.6)[:,0]
                amount = norm(thigh)*norm(shin)*(np.cos(curved)-cosine)/np.maximum(.28,-vector[:,2])
                side = foot[-2:]
                lift = self.tests[self.prefix+'clearance'+side]
                release = np.clip((lift*self.scale-.018)/.045,0,1)
                portion = np.clip(blur(release,.78),0,1)*(.91*self.jump+.53*self.unison)
                shift = np.minimum(portion*amount,np.maximum(0,lift-.018/self.scale))
                ankle[:,2] -= shift
                lift -= shift
                self.tests[self.prefix+'contact'+side] = lift*self.scale<.008
                adjustments.append(amount-shift)
            height += (self.jump+.48*self.unison)*(.66*np.minimum(*adjustments)+.22*np.maximum(*adjustments))
        return height

    def shoe(self,side,index):
        ankle,rotation = super().shoe(side,index)
        profile = self.sole*[1-2*index,1,1]-self.head('足首'+side)
        lift = self.tests[self.prefix+'clearance'+side]*self.scale
        lift -= self.walk*np.maximum(lift-.021,0)*np.exp(-np.maximum(0,lift-self.weight)*22)
        delay = [[.017,.008],[.012,-.003],[.004,.007]][self.actor][index]
        curl = np.maximum(0,1-((self.step-delay)/self.radius)**2)**2
        distance = [[.183,.123],[.363,.341],[.078,.086]][self.actor][index]
        sole = flight(self.step,self.radius)+distance*curl
        lift += self.jump*(sole-lift)
        lift += self.unison*(flight(TIME-self.sync,[.122,.125,.109][self.actor])-lift)
        pitch = np.arctan2(rotation[:,2,1],rotation[:,2,2])
        toes = window(self.apex-self.radius+.015,self.apex+self.radius-.01,.096)
        toe_angle = toes*(.215+[.29,.46,.045][self.actor]*curl)
        toe_angle += .21*window(self.sync-.096,self.sync+.096,.087)
        pitch_change = toe_angle-(self.jump+self.unison)*pitch
        pitch_change += self.rebounds*.081*np.tanh(lift/.056)
        rotation = rotation@Rotation.from_euler('x',blur(pitch_change,.72)[:,None]).as_matrix()
        if self.actor==1:
            ankle[:,1] -= .015*curl/self.scale
            ankle[:,0] += [.014,-.073][index]*curl/self.scale
            rotation = Rotation.from_euler('z',((1-2*index)*.28*curl)[:,None]).as_matrix()@rotation
        if self.actor==0:
            ankle[:,1] += [.079,.084][index]*curl/self.scale
        ankle[:,:2] += self.jump[:,None]*(blur(ankle[:,:2],.89)-ankle[:,:2])
        lift += self.jump*(blur(lift,.88)-lift)
        ankle[:,2] = .00525+lift/self.scale-(rotation[:,2]@profile.T).min(1)
        corrected = ankle.copy()
        for iteration in range(3):
            plant(corrected,rotation,profile,self.scale)
        change = np.clip(blur(self.jump+self.unison+self.rebounds,6)*4,0,1)
        ankle += (corrected-ankle)*change[:,None]
        self.tests[self.prefix+'ankle'+side] = ankle
        self.tests[self.prefix+'clearance'+side] = lift/self.scale
        self.tests[self.prefix+'contact'+side] = lift<.008
        return ankle,rotation

    def knee(self,index,side):
        thigh,knee,foot = [part+side for part in ('足','ひざ','足首')]
        hip = self.motion[self.prefix+'root/p']+self.head('下半身')
        hip += transform(self.after['下半身'],self.head(thigh)-self.head('下半身'))
        axis = unit(self.tests[self.prefix+'ankle'+side]-hip)
        shin = transform(self.after[thigh],self.head(knee)-self.head(thigh))
        center = project((hip+shin)*self.scale)
        tangent = (project((hip+shin+.035*np.cross(axis,shin))*self.scale)-center)/.035
        error = self.pixels[:,13+index]-center
        weight = self.trust[:,13+index]*self.active/(1+(norm(error)/70)**4)
        delta = dot(tangent,error)/(dot(tangent,tangent)+38**2)
        angle = fair(median(envelope(delta,.24)*weight,3)[:,None],22)[:,0]
        if self.actor==1:
            angle += (1-2*index)*.147*pulse(self.apex,.122)
        turn = Rotation.from_rotvec(axis*(angle*.83)[:,None]).as_matrix()
        self.write(thigh,turn@self.after[thigh],'下半身',False)
        self.write(knee,turn@self.after[knee],thigh,False)
        self.write(foot,self.after[foot],knee,False)


if __name__=='__main__':
    if '--legs-only' in sys.argv:
        build(Leap,destination)
    else:
        from arms_v12 import refine
        build(Leap,destination,refine)
