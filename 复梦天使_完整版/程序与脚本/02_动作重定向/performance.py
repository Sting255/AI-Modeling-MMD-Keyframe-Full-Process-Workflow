from pathlib import Path
import subprocess
import sys
import bpy
import numpy as np

tools = Path(__file__).resolve().parent
sys.path.insert(0, str(tools))
import dance

folder = tools.parent / '制作'
video = next((tools.parent / '动作参考').glob('*.mp4'))
frames = np.arange(5723)
seconds = frames / 30
beat = (seconds - .06) * 2.6


def smooth(values, radius):
    window = np.hanning(radius*2+3)[1:-1]
    return np.convolve(values, window / window.sum(), mode='same')


def voice(track=video, *, edition=None):
    if edition in (11,12,13,14,15,16,17):
        from face_v11 import articulation
        audio = subprocess.check_output(['ffmpeg','-v','error','-i',str(track),'-vn','-ac','2','-ar','12000','-f','f32le','-'])
        return articulation(seconds,np.frombuffer(audio,dtype='<f4').reshape(-1,2))
    audio = subprocess.check_output(['ffmpeg','-v','error','-i',str(track),'-vn','-ac','1','-ar','12000','-f','f32le','-'])
    waveform = np.frombuffer(audio,dtype='<f4')
    windows = np.lib.stride_tricks.sliding_window_view(np.pad(waveform,600),1200)[::400][:5723]
    spectrum = np.abs(np.fft.rfft(windows*np.hanning(1200)))
    power = np.sqrt((spectrum[:,32:230]**2).mean(1))
    open_mouth = np.clip((power-np.percentile(power,23))/np.percentile(power,90),0,1)
    high = spectrum[:,125:240].mean(1) / (spectrum[:,35:100].mean(1)+.001)
    singing = np.interp(seconds,[0,11.8,12.4,36.7,37,43,43.5,122.8,123.14,129,129.5,184,184.67,191],
                        [0,0,1,1,0,0,1,1,0,0,1,1,0,0])
    if track != video:
        singing = np.interp(seconds,[0,11.82,12.02,22.38,22.65,27.55,27.79,47.8,48.15,49.17,49.36,
                                     77.35,77.75,97.84,98.1,133.7,134.05,135.5,135.74,164.1,164.6,191],
                                    [0,0,1,1,0,0,1,1,0,0,1,1,0,0,1,1,0,0,1,1,0,0])
    return singing*smooth(open_mouth,1), smooth(np.clip(high,0,1),2)


def curve(bag, path, axis, values, stride, group):
    indices = np.unique(np.append(frames[::stride],len(frames)-1))
    track = bag.fcurves.new(path,index=axis,group_name=group)
    track.keyframe_points.add(len(indices))
    track.keyframe_points.foreach_set('co',np.column_stack((indices+1,values[indices])).astype('f').ravel())
    linear = bpy.types.Keyframe.bl_rna.properties['interpolation'].enum_items['LINEAR'].value
    track.keyframe_points.foreach_set('interpolation',np.full(len(indices),linear,'i'))
    track.update()


def expression(mesh, index, amplitude, vowel):
    keys = mesh.data.shape_keys
    action = bpy.data.actions.new('演唱 · '+mesh.name)
    slot = action.slots.new(keys.id_type,keys.name)
    bag = action.layers.new('表情').strips.new(type='KEYFRAME').channelbag(slot,ensure=True)
    keys.animation_data_create().action = action
    keys.animation_data.action_slot = slot
    rng = np.random.default_rng(740+index)
    blink = np.zeros(len(frames))
    wink = np.zeros(len(frames))
    for when in np.cumsum(rng.integers(68,148,70)):
        blink = np.maximum(blink,np.interp(frames-when,[-3,-1,0,3,5],[0,.93,1,.21,0]))
    for when in [[28.3,82.6,151.4],[21.65,53.97,78.22,115.55,174.1],[33.7,90.6,158.5]][index]:
        wink = np.maximum(wink,np.interp(seconds-when,[-.11,0,.13,.31],[0,1,1,0]))
    blink *= 1-wink
    mood = .5+.5*np.sin(beat*np.pi*.25+index*1.63)
    singing = amplitude*(.85 if index==1 else .53+.21*mood)
    smile = .31+.18*mood+.28*wink
    for name, values, stride in [('まばたき',blink,1),('ウィンク',wink,1),('口角上げ',smile,5),
                                 ('にこり',.12+.19*mood,6),('あ',singing*(.84-.45*vowel),2),
                                 ('い',singing*vowel*.67,2),('お',singing*(1-mood)*.26,2),
                                 ('上',.06+.12*mood,5)]:
        block = keys.key_blocks.get(name)
        if block:
            curve(bag, block.path_from_id('value'),0,values,stride,'表情')


def secondary(arm, roots, index):
    animation = arm.animation_data
    bag = animation.action.layers[0].strips[0].channelbag(animation.action_slot)
    lateral = np.gradient(smooth(roots[:,0],4))*30
    depth = np.gradient(smooth(roots[:,1],4))*30
    vertical = np.gradient(smooth(roots[:,2],3))*30
    lateral[[0,-1]] = depth[[0,-1]] = vertical[[0,-1]] = 0
    for bone in arm.pose.bones:
        if not bone.parent or bone.parent.name not in ('頭','上半身2','下半身','上半身','腰'):
            continue
        if not any(tag in bone.name for tag in ('Hair','String','Ribbon','Skirt','Knot','Tail','Ear_')):
            continue
        if 'Hairpin' in bone.name or 'HairAcc' in bone.name:
            continue
        phase = bone.head.x*12+index*2.35
        lag = int(2+abs(phase)%4)
        gain = .28 if '_F_Hair' in bone.name else .62 if 'Hair' in bone.name else .84
        if 'Skirt' in bone.name:
            gain = .25
        bone.rotation_mode = 'XYZ'
        path = bone.path_from_id('rotation_euler')
        for axis, motion in [(0,depth*.10+vertical*.047),(2,-.11*lateral)]:
            swing = np.roll(np.clip(motion,-.16,.16),lag)
            swing[:lag] = 0
            value = gain*(swing+.028*np.sin(beat*3.14159+phase+axis)+.016*np.sin(seconds*10+phase))
            curve(bag,path,axis,value,4,'发梢与配饰')


def side_screens(scene):
    curtain = scene.objects['紫夜幕布']
    for side in (-1,1):
        for panel in range(9):
            depth = 9.-panel*1.5
            lateral = side*(8.5-.17*panel)
            mesh = bpy.data.meshes.new('侧屏单元')
            mesh.from_pydata([(lateral,depth,.0),(lateral-side*.17,depth-1.5,.0),
                              (lateral-side*.17,depth-1.5,8.),(lateral,depth,8.)],[],[(0,1,2,3)])
            mesh.materials.append(curtain.data.materials[0])
            screen = bpy.data.objects.new('侧屏单元',mesh)
            curtain.users_collection[0].objects.link(screen)


def assemble():
    scene = bpy.context.scene
    bpy.context.preferences.filepaths.save_version = 0
    arms = dance.apply(scene)
    side_screens(scene)
    amplitude, vowel = voice()
    with np.load(folder / '动作' / 'dance_motion.npz') as motion:
        for index, arm in enumerate(arms):
            mesh = scene.objects[arm.name.replace('_arm','_mesh')]
            expression(mesh,index,amplitude,vowel)
            secondary(arm,motion[arm.name+'/root/p'],index)
    scene.frame_set(1)
    if '--test' not in sys.argv:
        import shots
        shots.apply(scene)
        assert len([marker for marker in scene.timeline_markers if marker.camera]) >= 30
    editor = scene.sequence_editor_create()
    audio = editor.strips.new_sound('复梦天使 · 参考音轨',str(video),channel=1,frame_start=1)
    audio.frame_final_duration = 5723
    scene.render.use_sequencer = False
    scene.frame_set(1)
    scene.render.fps, scene.render.fps_base = 30,1
    scene.frame_start, scene.frame_end = 1,5723
    bpy.ops.file.make_paths_relative()
    name = '动作联调.blend' if '--test' in sys.argv else '复梦天使_全曲.blend'
    bpy.ops.wm.save_as_mainfile(filepath=str(folder / name),compress=True)
    print('Saved',name,len(scene.timeline_markers),audio.frame_final_duration,flush=True)


if __name__ == '__main__':
    assemble()
