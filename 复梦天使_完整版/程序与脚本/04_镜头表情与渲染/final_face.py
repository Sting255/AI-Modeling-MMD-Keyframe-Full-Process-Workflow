import csv
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / '制作/原生60帧/最终交付/面部'
COUNT = 11446
TIME = np.arange(COUNT)/60
LINES = [
    (11.82,14.69,'A','uaaEaoeeiei'),
    (14.90,17.46,'B','EUEiaouaaa'),
    (17.99,21.01,'C','eeaioaueeea'),
    (21.07,22.27,'C','oieeou'),
    (22.57,23.25,'AB','ei'),
    (24.09,27.55,'A','aieiouaeei'),
    (27.77,29.41,'B','oiiaeUiieeuau'),
    (30.25,33.25,'C','aaieaieiai'),
    (33.35,34.57,'A','iUai'),
    (34.89,35.55,'BC','oa'),
    (36.64,40.42,'B','eooaeeiaao'),
    (40.69,42.85,'C','auiaauo'),
    (43.19,47.68,'ABC','ieUeaeo'),
    (97.97,100.91,'B','eieoaiiieua'),
    (101.07,104.06,'B','oiioeoaaeea'),
    (104.06,106.65,'A','eEAeaEoeo'),
    (106.84,107.87,'A','eae'),
    (108.69,110.37,'C','eioaA'),
    (110.37,113.35,'C','aeOeeaiiuaee'),
    (113.35,115.47,'B','aoeeeua'),
    (116.39,119.38,'A','ieeiueeieEi'),
    (119.49,121.65,'BC','eUuaoa'),
    (122.76,126.57,'C','eooaeeiaao'),
    (126.84,129.00,'B','auiaauo'),
    (129.31,133.83,'ABC','ieUeaeo'),
    (133.83,135.23,'C','ao'),
]
for offset in (0,86.15):
    for start, end, code in [
        (49.04,54.35,'auaeeoiae'+('ie' if offset else 'uo')),
        (54.64,59.92,'euaeaoiiiAe' if offset else 'iuiaaueuiAe'),
        (59.92,61.57,'iiiee'),(61.57,67.37,'iiaeOeaaoeo'),
        (67.37,70.55,'aaeiee'),(70.55,71.84,'eeiao'),
        (71.84,73.22,'aaiioe'),(73.22,75.12,'ieiE'),
        (76.57,78.54,'iEiE'),(79.19,81.64,'ieiei'),
    ]:
        LINES.append((start+offset,end+offset,'ABC',code))
LINES.sort()


def analyze():
    from scipy.io import wavfile
    from scipy.ndimage import gaussian_filter1d
    from final_face_audio import separate
    if not (OUT/'voice.wav').exists():
        separate()
    rate, voice = wavfile.read(OUT/'voice.wav')
    assert rate == 44100 and abs(len(voice)/rate-COUNT/60)<.03
    windows = np.lib.stride_tricks.sliding_window_view(np.pad(voice,1024),2048)[::735][:COUNT]
    bands = abs(np.fft.rfft(windows*np.hanning(2048).astype('f')))[:,6:175]
    level = 20*np.log10(1e-6+np.linalg.norm(bands,axis=1)/886)
    power = gaussian_filter1d(np.clip((level+47)/22,0,1),1.35)
    spectral = bands/(np.linalg.norm(bands,axis=1,keepdims=True)+1e-6)
    change = gaussian_filter1d(1-(spectral*np.roll(spectral,2,axis=0)).sum(axis=1),1)
    tracks = np.zeros((3,COUNT,5))
    rows = []
    for start,end,cast,code in LINES:
        marks = np.linspace(start,end,len(code)+1)
        radius = min(.195,.4*(marks[1]-start))
        for index,mark in enumerate(marks[1:-1],1):
            ids = np.flatnonzero(abs(TIME-mark)<=radius)
            cost = power[ids]-.65*change[ids]+.32*((TIME[ids]-mark)/radius)**2
            marks[index] = TIME[ids[cost.argmin()]]
        shapes = np.zeros((COUNT,5))
        seal = np.ones(COUNT)
        for letter,left,right in zip(code,marks,marks[1:]):
            width = min(.065,(right-left)*.38)
            weight = np.interp(TIME+1/60,[left-width,left+width,right-width,right+width],[0,1,1,0])
            if letter.isupper():
                seal *= np.interp(TIME-left,[-.073,-.026,.005,.065],[1,0,0,1])
            shapes[:,'aieou'.index(letter.lower())] += weight
            rows.append((cast,round(left,3),round(right,3),round(left*60)+1,round(right*60),letter))
        shapes /= np.maximum(1,shapes.sum(axis=1,keepdims=True))
        for role in cast:
            tracks['ABC'.index(role)] += shapes*seal[:,None]
    tracks *= (np.interp(TIME+1/60,TIME,power)**.82)[None,:,None]
    tracks = gaussian_filter1d(tracks,1.05,axis=1)
    tracks /= np.maximum(1,tracks.sum(axis=2,keepdims=True))
    for name,header,records in [
        ('音节',['角色','起秒','止秒','首帧','末帧','元音大写标闭唇'],rows),
        ('分唱',['起秒','止秒','角色','拟合元音'],LINES),
    ]:
        with (OUT/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as handle:
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(records)
    return tracks


def perform(index, mouth):
    role = 'ABC'[index]
    rng = np.random.default_rng(750+index)
    def pulse(events,width):
        return np.max([np.exp(-((TIME-event)/width)**2) for event in events],axis=0)
    cue = pulse([start-.08 for start,_,cast,_ in LINES if role in cast],.32)
    wink = pulse([[52.85,139.91],[16.97,100.41],[41.88,124.41]][index],.102)
    happy = pulse([[35.81,77.94,178.47],[47.99,82.73,177.83],[23.57,89.85,178.89]][index],.19)
    blink = np.zeros(COUNT)
    for instant in np.cumsum(rng.uniform(2.45,5.25,85)):
        if instant>190:
            break
        if (wink+happy+cue)[abs(TIME-instant)<.34].max()>.35:
            continue
        blink = np.maximum(blink,np.interp(TIME-instant,[-.084,-.012,.021,.081,.16],[0,1,1,.41,0]))
    opened = np.clip(1-blink-wink-happy,0,1)
    volume = mouth.sum(axis=1)
    emphasis = np.convolve(volume,np.hanning(31)/15,'same')
    anchors = np.arange(0,194,1.75)
    warmth = np.interp(TIME,anchors,rng.uniform(.09,.23,len(anchors)))
    smile = warmth+.12+.19*emphasis+.31*happy+.19*wink+.18*pulse([179,181],2)
    wide,front,mid,rounded,narrow = mouth.T*[.96,.91,1][index]
    return {'まばたき':blink,'笑い':happy,'ウィンク右' if index==1 else 'ウィンク':wink,
            '下眼上':.19*smile*opened,'びっくり':.13*cue*opened,
            'にこり':.43*smile,'上':.05+.19*cue+.12*emphasis,
            '上右' if index==1 else '上左':.13*wink,
            '悲し':.11*pulse([23.8,35.98,48.2,97.37,115.91,122.1,168.6],.45),
            '口角上げ':smile*(1-.88*(rounded+narrow)-.35*wide),
            'あ':.82*wide+.08*mid,'い':.64*front,'え':.67*mid,'お':.75*rounded,'う':.66*narrow}


def bake(verify):
    import bpy
    scene = bpy.context.scene
    dest = OUT/'face.blend'
    if not verify and Path(bpy.data.filepath).resolve()==dest.resolve():
        raise ValueError('Input and output must differ')
    frames = np.asarray(scene.get('source_frames',range(scene.frame_end-scene.frame_start+1)),dtype=int)
    assert frames.min()>=0 and frames.max()<COUNT and scene.render.fps/scene.render.fps_base==60
    tracks = np.load(OUT/'face.npz')
    actors = {}
    for obj in scene.objects:
        if obj.type!='MESH' or not obj.data.shape_keys or not obj.find_armature():
            continue
        keys = obj.data.shape_keys
        if 'まばたき' not in keys.key_blocks:
            continue
        bones = obj.find_armature().data.bones
        role = 'A' if 'スカート_0_0' in bones else 'B' if 'Ctr_L_SkirtA_01' in bones else 'C'
        if role in actors:
            raise ValueError('Ambiguous actor '+role)
        actors[role] = obj
        if verify:
            continue
        if keys.animation_data and keys.animation_data.action:
            raise ValueError('Existing shape animation '+obj.name)
        action = bpy.data.actions.new('Face '+role)
        slot = action.slots.new(keys.id_type,keys.name)
        bag = action.layers.new('Face').strips.new(type='KEYFRAME').channelbag(slot,ensure=True)
        keys.animation_data_create().action = action
        keys.animation_data.action_slot = slot
        linear = bpy.types.Keyframe.bl_rna.properties['interpolation'].enum_items['LINEAR'].value
        for name in tracks.files:
            if not name.startswith(role+'/'):
                continue
            block = keys.key_blocks[name[2:]]
            values = tracks[name][frames]
            ids = np.flatnonzero(np.r_[True,np.diff(values)!=0] | np.r_[np.diff(values)!=0,True])
            curve = bag.fcurves.new(block.path_from_id('value'),index=0)
            curve.keyframe_points.add(len(ids))
            curve.keyframe_points.foreach_set('co',np.column_stack((ids+scene.frame_start,values[ids])).astype('f').ravel())
            curve.keyframe_points.foreach_set('interpolation',np.full(len(ids),linear,dtype='i'))
            curve.update()
    assert set(actors)==set('ABC')
    if not verify:
        scene.frame_set(scene.frame_start)
        bpy.ops.wm.save_as_mainfile(filepath=str(dest),copy=True,relative_remap=True)
        return
    import json
    report = {}
    for role,obj in actors.items():
        keys = obj.data.shape_keys
        curves = keys.animation_data.action.layers[0].strips[0].channelbag(keys.animation_data.action_slot).fcurves
        worst = 0
        for curve in curves:
            expected = tracks[role+'/'+curve.data_path.split('"')[1]][frames]
            actual = np.array([curve.evaluate(scene.frame_start+pos) for pos in range(len(frames))])
            worst = max(worst,float(abs(actual-expected).max()))
        assert worst<1e-5 and len(curves)==15
        report[role] = dict(mesh=obj.name,error=worst,channels=len(curves))
        for key in ['あ','まばたき','口角上げ']:
            pos = int(tracks[role+'/'+key][frames].argmax())
            scene.frame_set(pos+scene.frame_start)
            block = keys.key_blocks[key]
            value = block.value
            def coords():
                mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
                points = np.empty(len(mesh.vertices)*3,'f')
                mesh.vertices.foreach_get('co',points)
                return points.reshape(-1,3)
            posed = coords()
            block.value = 0
            resting = coords()
            block.value = value
            distance = np.linalg.norm(posed-resting,axis=1)
            assert distance.max()>1e-6,(role,key,value)
            report[role][key] = [pos+scene.frame_start,value,int((distance>1e-6).sum()),float(distance.max())]
    (OUT/'验证.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(report)


if __name__=='__main__':
    if 'bpy' in sys.modules:
        bake('--verify' in sys.argv)
    else:
        OUT.mkdir(parents=True,exist_ok=True)
        tracks = {}
        for index,mouth in enumerate(analyze()):
            for key,values in perform(index,mouth).items():
                assert np.isfinite(values).all() and values.min()>=0 and values.max()<=1
                tracks['ABC'[index]+'/'+key] = values.astype('f')
        np.savez_compressed(OUT/'face.npz',**tracks)
