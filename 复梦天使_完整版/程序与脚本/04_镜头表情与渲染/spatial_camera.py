import csv
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from final_camera import BASE, COUNT, geometry, read_vmd


HOME = BASE/'空间运镜版'
TRACK = HOME/'camera.npz'


def interpolate(times):
    keys = read_vmd()
    index = np.searchsorted(keys[:, 0], times).clip(1, len(keys)-1)
    before, after = keys[index-1], keys[index]
    fraction = ((times-before[:, 0])/(after[:, 0]-before[:, 0]))[:, None]
    start_x, end_x, start_y, end_y = after[:, 8:32].reshape(-1, 6, 4).transpose(2, 0, 1)/127
    def cubic(value, first, second):
        return 3*value*(1-value)*((1-value)*first+value*second)+value**3
    low, high = np.zeros_like(start_x), np.ones_like(start_x)
    for step in range(20):
        param = (low+high)/2
        mask = cubic(param, start_x, end_x)<fraction
        low, high = np.where(mask, param, low), np.where(mask, high, param)
    weight = cubic(param, start_y, end_y)[:, [4, 0, 1, 2, 3, 3, 3, 5]]
    channels = [1, 2, 3, 4, 5, 6, 7, 32]
    return (before[:, channels]+weight*(after[:, channels]-before[:, channels])).T


def design():
    from scipy.interpolate import PchipInterpolator
    from scipy.ndimage import gaussian_filter1d, maximum_filter1d
    from scipy.spatial.transform import Rotation

    data = np.load(BASE/'运镜版/全曲/motion.npz')
    actors = geometry(data)
    heads = np.stack([actor[2] for actor in actors], 1)
    def smooth(values, sigma=16):
        return gaussian_filter1d(values, sigma, axis=0, mode='nearest')
    group = smooth((heads.max(1)+heads.min(1))*.5, 30)
    lead = smooth(heads, 12)
    eyes = np.zeros((COUNT, 3))
    matrices = np.zeros((COUNT, 3, 3))
    lenses = np.zeros(COUNT)
    focus = np.full(COUNT, -1)
    cuts = []
    def add(start, label):
        cuts.append((start, label))
    def pose(span, center, distance, yaw, pitch, roll, lens):
        right = np.stack([np.cos(yaw), np.sin(yaw), yaw*0], 1)
        front = np.stack([-np.sin(yaw)*np.cos(pitch), np.cos(yaw)*np.cos(pitch), np.sin(pitch)], 1)
        up = np.cross(right, front)
        horizontal = right*np.cos(roll[:, None])+up*np.sin(roll[:, None])
        matrices[span] = np.stack([horizontal, np.cross(horizontal, front), -front], 2)
        eyes[span] = center-front*distance[:, None]
        lenses[span] = lens

    def verse(start, end, cues, label):
        span = slice(start, end)
        timeline = np.arange(start,end)/60
        controls = np.array(cues)
        yaw, elevation, height, distance, offset, roll = PchipInterpolator(
            controls[:,0], controls[:,1:])(timeline.clip(controls[0,0],controls[-1,0])).T
        center = group[span].copy()
        center[:,0] += offset
        center[:,2] = height
        pose(span, center, distance, np.radians(yaw), np.arcsin((height-elevation)/distance),
             np.radians(roll), 44)
        add(start, label)

    def chorus(origin, last, repeat):
        frames = np.arange(origin,last)
        times = (frames-origin)/2
        for cut in [21,396,487,507,527,1115,1312]:
            times[times==cut-.5] = cut-1
        span = slice(origin,last)
        radius, lateral, vertical, depth, pitch, yaw, roll, angle = interpolate(times)
        center = group[span].copy()
        center[:,0] += lateral*.045
        center[:,2] = 1.03+(vertical-10.4)*.075
        distance = (-radius-depth*np.cos(yaw)*np.cos(pitch))*.103
        distance = np.clip(distance, 2.8, 6.55)
        lens = 36*9/32/np.tan(np.radians(angle)/2)
        yaw *= .62
        pitch *= .55
        roll *= .65
        for first, stop, name in [(0,21,'领舞亮相'), (21,396,'三人推拉'), (396,487,'横向弧移'),
                                  (487,507,'左侧接拍'),(507,527,'右侧接拍'),(527,1115,'三人连续跟拍'),
                                  (1115,1312,'舞台远景'),(1312,1522,'回到三人')]:
            if origin+first*2>=last:
                continue
            add(origin+first*2, name)
            section = slice(first*2,stop*2)
            if first in (0,487,507):
                actor = {0:1,487:0,507:2}[first]
                head = lead[frames[section],actor]
                center[section] = head
                center[section,2] -= .11
                distance[section] = 2.22+(distance[section]-2.8)*.5
                if first == 0:
                    distance[section] = -radius[section]*.085
                    center[section,2] += .095
                else:
                    yaw[section] += .075 if actor==0 else -.075
                    distance[section] += np.linspace(0,.32,len(head))
                focus[frames[section]] = actor
            elif first == 396:
                distance[section] -= .45
                center[section,2] = 1.01
            elif first == 1115:
                phase = np.linspace(0,1,len(frames[section]))
                distance[section] = 7.35-.95*phase
                yaw[section] = np.radians(-12+17*phase)
                pitch[section] = -.08+.065*phase
                center[section,0] = group[frames[section],0]-.18+.30*phase
                center[section,2] = 1.13
                roll[section] = 0
                lens[section] = 37
            elif first == 527:
                weights = np.zeros((len(frames),3))
                for actor, begin, finish in [(0,837,920),(2,920,1010),(1,1010,1064)]:
                    weights[(times>=begin)&(times<finish),actor] = 1
                weights = smooth(weights, 23)
                influence = weights.sum(1)
                subject = (lead[span]*weights[:,:,None]).sum(1)
                center[:,:2] += (subject[:,:2]-center[:,:2]*influence[:,None])*.85
                center[:,2] += (1.29-center[:,2])*influence
                distance += (3.03-distance)*influence*.86
                if repeat:
                    center[:,0] = center[:,0]*(1-.75*influence)+group[span,0]*.75*influence
                    distance += .78*influence
                    yaw += np.radians(-4)*influence
            elif first == 1312:
                center[section,2] = 1.01
                distance[section] = np.clip(distance[section],4.95,6.1)
        for index in [0,21,396,487,507,527,1115,1312]:
            stop = next(value for value in [21,396,487,507,527,1115,1312,1522] if value>index)
            section = slice(index*2,stop*2)
            if len(frames[section]):
                for array in [center,distance,yaw,pitch,roll]:
                    array[section] = smooth(array[section], 5)
        pose(span, center, distance, yaw, pitch, roll, lens)

    verse(0, 2903, [
        (0,-8,1.3,1,6.6,0,0),(6,0,.69,.99,5.3,0,0),(11.8,5,.85,1.1,4.75,0,0),
        (14.8,1,1.16,1.22,4.1,0,0),(17,-3,1.35,1.26,3.75,0,-1),
        (21,1,.85,1.07,4.55,0,0),(24,7,.62,1.0,5,0,0),(27,3,.74,1.09,4.7,0,0),
        (29,0,.8,1,5.75,0,0),(32.7,0,.8,1,5.75,0,0),(36,-5,.94,1.1,4.8,0,0),
        (40,-3,1.3,1.16,4.65,.03,1),(43,2,1.08,1.1,4.9,0,0),(48.38,0,.65,.99,5.4,0,0)],'开场与主歌')
    chorus(2903,5946,False)
    verse(5946,8072,[
        (99.1,-6,1.22,1.04,5.8,0,0),(103,0,.88,1.2,4.7,0,0),
        (106,4,1.19,1.24,4.34,0,0),(109,0,.73,1,5.3,0,0),
        (113,0,.7,1,6,0,0),(118,0,.7,1,6,0,0),(121,0,.8,1,5.2,0,0),
        (125,6,1.25,1.14,4.7,0,0),(129,-2,1,1.21,4.1,0,0),
        (134.54,0,.68,1,5.45,0,0)],'第二主歌与叠位')
    chorus(8072,11115,True)
    verse(11115,COUNT,[(185.25,0,1,1,5.3,0,0),(187,0,.84,.93,5.65,0,0),
                       (190,0,.84,.93,5.92,0,0)],'谢幕')
    locked = slice(6540,7260)
    blend = np.interp(np.arange(6540,7260), [6540,6700,7120,7259],[0,1,1,0])
    blend = blend**2*(3-2*blend)
    eyes[locked] += (data['camera']-eyes[locked])*blend[:,None]
    lenses[locked] += (data['focal']*36/1920-lenses[locked])*blend
    original = Rotation.from_matrix(matrices[locked]).as_rotvec()
    fixed = np.array([np.pi/2+float(data['tilt']),0,0])
    matrices[locked] = Rotation.from_rotvec(original+(fixed-original)*blend[:,None]).as_matrix()
    vertices = np.stack([actor[0][:,:3] for actor in actors],1)
    active = (focus[:,None]<0)|(focus[:,None]==np.arange(3))
    lead_mask = np.zeros(COUNT,bool)
    lead_mask[2903+1640:2903+2140] = True
    for start, end in [(start,stop) for (start,name),stop in zip(cuts,[entry[0] for entry in cuts[1:]]+[COUNT])]:
        span = slice(start,end)
        local = np.einsum('nabc,ncd->nabd',vertices[span]-eyes[span,None,None],matrices[span])
        demand = np.maximum(abs(local[:,:,:,0])/.459,abs(local[:,:,:,1])/.251)*lenses[span,None,None]/36+local[:,:,:,2]
        required = np.where(active[span],demand.max(2),0).max(1).clip(0)
        required[lead_mask[span]] = 0
        correction = smooth(maximum_filter1d(required, 47), 13)
        eyes[span] += matrices[span,:,2]*correction[:,None]
    for boundary in [5946,11115]:
        span = slice(boundary-52,boundary+52)
        blend = np.linspace(0,1,104)
        blend = (blend*blend*(3-2*blend))[:,None]
        for values in [eyes,lenses[:,None]]:
            values[span] = values[boundary-52]+(values[boundary+51]-values[boundary-52])*blend
        start,finish = Rotation.from_matrix(matrices[[boundary-52,boundary+51]]).as_rotvec()
        matrices[span] = Rotation.from_rotvec(start+(finish-start)*blend).as_matrix()
    cuts = [item for item in cuts if item[0] not in (5946,11115)]
    quats = Rotation.from_matrix(matrices).as_quat()[:,[3,0,1,2]]
    starts = np.array([item[0] for item in cuts])
    np.savez(TRACK,eye=eyes,rotation=quats,lens=lenses,cuts=starts,focus=focus)
    with (HOME/'镜头表.csv').open('w', encoding='utf-8-sig',newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['首帧','起秒','结束秒','镜头'])
        for (start,label),stop in zip(cuts,[*starts[1:],COUNT]):
            writer.writerow([start+1,round(start/60,3),round(stop/60,3),label])
    speeds = np.linalg.norm(np.diff(eyes,axis=0),axis=1)
    speeds[starts[1:]-1]=0
    print('Peak translation per frame',speeds.max(),speeds.argmax()/60)
    assert np.isfinite(eyes).all() and np.min(lenses)>0


def bake():
    import bpy
    track = np.load(TRACK)
    scene = bpy.context.scene
    assert scene.frame_end == COUNT
    for marker in scene.timeline_markers:
        if marker.camera:
            marker.camera = None
    camera = bpy.data.objects.new('空间跟拍', bpy.data.cameras.new('空间跟拍'))
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera.rotation_mode = 'QUATERNION'
    camera.data.sensor_fit = 'HORIZONTAL'
    camera.data.sensor_width = 36
    camera['credit'] = '镜头原作 千月其一 · 仅供非商用 · 禁止二次配布'
    for obj,channel,values in [(camera,'location',track['eye']),(camera,'rotation_quaternion',track['rotation']),
                               (camera.data,'lens',track['lens'][:,None])]:
        obj.keyframe_insert(data_path=channel,frame=1)
        animation = obj.animation_data
        bag = animation.action.layers[0].strips[0].channelbag(animation.action_slot)
        for column, series in enumerate(values.T):
            curve = bag.fcurves.find(channel,index=column)
            curve.keyframe_points.add(COUNT-1)
            curve.keyframe_points.foreach_set('co',np.column_stack([np.arange(1,COUNT+1),series]).ravel())
            for point in curve.keyframe_points:
                point.interpolation = 'CONSTANT'
            curve.update()
    for index in [0,2945,3877,6950,11114,11445]:
        scene.frame_set(index+1)
        assert np.allclose(camera.location,track['eye'][index],atol=1e-5)
        assert np.allclose(camera.rotation_quaternion,track['rotation'][index],atol=1e-5)
    scene.frame_set(1)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(HOME/'空间运镜.blend'),copy=True,relative_remap=True)


if __name__ == '__main__':
    HOME.mkdir(exist_ok=True)
    if 'bpy' in sys.modules:
        bake()
    else:
        design()
