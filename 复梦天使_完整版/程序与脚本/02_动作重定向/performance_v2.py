from pathlib import Path
import sys
import json
import bpy
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import dance
edition = next(number for number in range(17,1,-1) if f'--v{number}' in sys.argv)

import shots
import dance_physics
import dance_check
from performance import folder,side_screens,voice,video,seconds,curve,smooth


def pulse(times,width):
    return np.max([np.exp(-((seconds-event)/width)**2) for event in times],axis=0)


def face(arm,actor,volume,vowel):
    mesh = bpy.context.scene.objects[arm.name.replace('_arm','_mesh')]
    keys = mesh.data.shape_keys
    action = bpy.data.actions.new('演唱与表情 · '+mesh.name)
    slot = action.slots.new(keys.id_type,keys.name)
    bag = action.layers.new('表情').strips.new(type='KEYFRAME').channelbag(slot,ensure=True)
    keys.animation_data_create().action = action
    keys.animation_data.action_slot = slot
    if edition >= 11:
        from face_v11 import perform
        with np.load(dance.OUT/'reactions.npz') as reactions:
            values,axis = perform(seconds,actor,volume,vowel,reactions[str(actor)])
        return apply_face(arm,keys,bag,values,axis)
    values,axis = legacy_face(actor,volume,vowel)
    apply_face(arm,keys,bag,values,axis)


def legacy_face(actor,volume,vowel):
    rng = np.random.default_rng(181+actor)
    blink = np.zeros(len(seconds))
    for instant in np.cumsum(rng.uniform(1.7,5.6,65)):
        blink = np.maximum(blink,np.interp(seconds-instant,[-.079,-.01,.018,.065,.15],[0,.96,1,.53,0]))
    accents = [[27.6,81.4,114,150.1],[20.85,52.55,75.92,137.9,174.2],[32.4,89.8,119.4,158.5]][actor]
    wink = pulse(accents,.108)
    happy = pulse([11.6+actor*.19,23.55,36.4,55.12,79.1+actor*.16,98.,122.38,141.2,164.7,177.,185.25],.255)
    if edition>=4:
        with np.load(dance.OUT/'reactions.npz') as reactions:
            look,joy,spark = reactions[str(actor)].T
        happy = np.maximum(happy,joy*.93)
        if edition>=7:
            happy *= .87 if edition==10 else .58
            blink *= 1-.9*spark
    peak = pulse([12.55,19.42,23.28,29.87,44.34,53.6,68.2,75.45,92.6,110.91,117.2,129.61,137.65,149.,160.47,175.6,184.7],.64)
    chorus = np.interp(seconds,[110,111,122.5,123.5,129,130,184,185],[0,1,1,0,0,1,1,0])
    melody = smooth(volume,8)
    voiced = np.clip((volume-.15*melody)*1.55,0,1)
    lead = 1 if actor==1 else .44+.29*chorus+.16*np.sin(seconds*.9+actor*1.2)
    singing = np.clip(voiced*lead,0,1)
    wide = np.clip(smooth(vowel,1)*1.28,0,1)
    roundness = np.clip((.37-wide)*2.2,0,1)*(.56+.38*np.cos(seconds*6.1))
    smile = np.clip(.2+.2*melody+.21*peak+.14*chorus+.36*happy+.26*wink+.07*np.sin(seconds*2.05+actor),0,.86)
    if edition>=4:
        smile = np.minimum(.96,smile+.22*spark)
        peak = np.maximum(peak,.85*spark)
    if edition==10:
        jump = pulse([[31.82,101.08,143.21,174.74],[31.04,101.07,142.4,178.62],[31.49,101.1,143.57,155.48]][actor],.14)
        happy = np.maximum(happy,jump*.84)
        smile = np.clip(smile+.08+.24*jump,0,.99)
        singing = np.clip(1.14*singing+.32*jump,0,1)
    shut = np.maximum(blink,happy)
    values = {'まばたき':blink*(1-happy)*(1-wink),'笑い':happy*(1-wink),'ウィンク右' if actor==1 else 'ウィンク':wink,
              '下眼上':(.11+.17*smile)*(1-shut)*(1-wink),'びっくり':.25*peak*(1-shut)*(1-wink),
              'にこり':.55*smile,'上':.09+.21*peak+.08*melody,'上左':.1*wink,'悲し':.13*(1-chorus)*(1-melody),
              '口角上げ':smile,'口角上げ左':.1*wink,'口横広げ':.13*smile,
              'あ':singing*(1-.67*wide)*(1-roundness)*.82,'い':singing*wide*.56,
              'お':singing*roundness*.67,'え':singing*wide*(1-wide)*.61,'う':roundness*singing*.22,
              'ワ':peak*singing*.14+.17*happy}
    glances = np.cumsum(rng.uniform(.42,1.52,230))
    times = np.repeat(glances,2)+np.tile([-.06,.06],len(glances))
    def glance(scale):
        angles = np.clip(rng.normal(size=len(glances)+1),-1.7,1.7)*scale
        return np.interp(seconds,times,np.repeat(angles,2)[1:-1])
    axis = np.column_stack([glance(.034)+.027*peak,np.zeros(len(seconds)),glance(.057)+.04*wink])
    if edition>=4:
        axis[:,2] = axis[:,2]*.3+look
        if edition>=7:
            axis[:,0] *= 1-spark
            axis[:,2] += (look-axis[:,2])*spark
    return values,axis


def apply_face(arm,keys,bag,values,axis):
    for name,track in values.items():
        block = keys.key_blocks.get(name)
        if block:
            curve(bag,block.path_from_id('value'),0,track.clip(0,1),1,'演唱表情')
    bone = arm.pose.bones['両目']
    bone.rotation_mode = 'QUATERNION'
    animation = arm.animation_data
    bag = animation.action.layers[0].strips[0].channelbag(animation.action_slot)
    local = axis@np.array(bone.bone.matrix_local)[:3,:3]
    quats = np.column_stack((np.ones(len(seconds)),local*.5))
    quats /= np.linalg.norm(quats,axis=1)[:,None]
    for index,column in enumerate(quats.T):
        curve(bag,bone.path_from_id('rotation_quaternion'),index,column,1,'眼神')


def retime(scene):
    for action in bpy.data.actions:
        if not action.users:
            continue
        for layer in action.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    for track in bag.fcurves:
                        points = track.keyframe_points
                        values = np.empty((len(points),2),'f')
                        points.foreach_get('co',values.ravel())
                        values[:,0] = values[:,0]*2-1
                        if edition>=5 and len(values)==dance.COUNT and action.name.startswith('复梦天使 · '):
                            padded = np.pad(values[:,1],1,mode='edge')
                            middle = (9*(padded[1:-2]+padded[2:-1])-padded[:-3]-padded[3:])/16
                            dense = np.empty((len(values)*2-1,2),'f')
                            dense[::2] = values
                            dense[1::2,0] = values[:-1,0]+1
                            dense[1::2,1] = middle
                            points.add(len(middle))
                            linear = bpy.types.Keyframe.bl_rna.properties['interpolation'].enum_items['LINEAR'].value
                            points.foreach_set('interpolation',np.full(len(dense),linear,dtype='i'))
                            values = dense
                        points.foreach_set('co',values.ravel())
                        track.update()
    for marker in scene.timeline_markers:
        marker.frame = marker.frame*2-1
    scene.render.fps,scene.render.fps_base = 60,1
    scene.frame_start,scene.frame_end = 1,11446
    scene.frame_set(1)


def assemble():
    sixth = edition>=6
    fifth = edition>=5
    fourth = edition>=4
    third = edition>=3
    scene = bpy.context.scene
    bpy.context.preferences.filepaths.save_version = 0
    arms = dance.apply(scene)
    side_screens(scene)
    soundtrack = video
    if edition >= 10:
        from music_v10 import wave
        soundtrack = wave
    volume,vowel = voice(soundtrack,edition=edition)
    with np.load(dance.OUT/'dance_motion.npz') as data:
        for actor,arm in enumerate(arms):
            face(arm,actor,volume,vowel)
            dance_check.export(arm,data)
    if fourth:
        scene['dance_version'] = edition
    markers = shots.fixed(scene) if fifth else shots.apply(scene)
    retime(scene)
    assert (len(markers),markers[-1].frame)==((1,1) if fifth else (33,11081))
    if '--draft' not in sys.argv:
        if third:
            import cloth_v3
            report = cloth_v3.bake(scene,arms)
        else:
            report = dance_physics.bake(scene,arms)
        (dance.OUT/'physics.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    if sixth:
        stage = json.loads((dance.OUT/'stage.json').read_text(encoding='utf8'))
        scene.camera.location = stage['camera']
        scene.camera.rotation_euler = (np.pi/2+stage['tilt'],0,0)
        scene.camera.data.lens = stage['focal']*scene.camera.data.sensor_width/1920
        for arm,scale in zip(arms,stage['scale']):
            group = bpy.data.objects.new('舞者比例 · '+arm.name,None)
            scene.collection.objects.link(group)
            group.scale = (scale,)*3
            arm.parent.parent = group
    editor = scene.sequence_editor_create()
    title = '复梦天使 · 中文版' if edition >= 10 else '复梦天使 · 参考音轨'
    audio = editor.strips.new_sound(title,str(soundtrack),channel=1,frame_start=1)
    audio.frame_final_duration = scene.frame_end
    scene.render.use_sequencer = False
    scene.frame_set(1)
    bpy.ops.file.make_paths_relative()
    filename = '复梦天使_60帧联调.blend' if '--draft' in sys.argv else '复梦天使_全曲_60fps.blend'
    if third:
        scene['dance_version'] = edition
        filename = filename.replace('.blend','_'+dance.OUT.name+'.blend')
    bpy.ops.wm.save_as_mainfile(filepath=str(folder/filename),compress=True)
    print('Saved',filename,len(markers),scene.frame_end,flush=True)


if __name__=='__main__':
    assemble()
