from pathlib import Path
import json
import bpy
from mathutils import Vector


scene = bpy.context.scene
version = {8:'第八版',9:'第九版'}[scene['dance_version']]
assert len(scene.timeline_markers)==1
wide = scene.camera
shots = [
    (0,6.20,'开场',(-1.20,-8.2,1.58),(.12,-6.94,1.04),(0,.33,1.24),(0,.26,1.07),34,40),
    (6.20,9.29,'迎接',(.49,-5.73,1.39),(-.35,-5.62,1.34),(0,0,1.37),(0,0,1.33),47,49),
    (18.52,21.60,'接力',(-.55,-5.96,1.47),(.58,-5.92,1.52),(-.15,-.42,1.37),(.15,-.55,1.37),46,46),
    (21.60,24.68,'比心',(.17,-5.46,1.49),(-.07,-5.12,1.41),(0,-.28,1.43),(0,-.14,1.44),54,61),
    (33.91,36.99,'牵手',(-.38,-5.7,1.51),(.23,-5.64,1.33),(0,.24,1.31),(0,.34,1.05),49,46),
    (52.37,58.52,'回旋',(-1.56,-6.01,1.24),(-.27,-5.92,1.56),(-.25,.06,1.25),(-.13,.1,1.30),45,48),
    (64.68,67.75,'回应',(.61,-5.48,1.61),(-.15,-5.32,1.44),(-.16,.14,1.38),(-.08,.12,1.39),48,50),
    (79.29,80.83,'托手',(-.34,-5.78,1.42),(.24,-5.54,1.36),(-.12,-.92,1.43),(0,-1.07,1.44),53,57),
    (82.37,85.45,'对视',(.13,-5.88,1.37),(.93,-5.74,1.52),(0,-.11,1.39),(.1,0,1.35),45,48),
    (104.68,110.83,'间奏',(1.53,-6.62,1.79),(-.69,-6.06,1.15),(0,-.18,1.13),(0,.08,1.22),39,44),
    (123.14,129.29,'副歌',(-.72,-6.37,1.24),(.87,-6.21,1.58),(0,.23,1.16),(0,.21,1.24),43,45),
    (147.75,153.91,'合唱',(.91,-6.2,1.38),(-.98,-6.14,1.52),(-.14,.06,1.32),(-.04,.15,1.27),45,46),
    (166.22,172.37,'返场',(-1.38,-6.41,1.72),(.31,-6.13,1.18),(0,.32,1.31),(0,.22,1.15),46,43),
    (183.14,190.77,'谢幕',(.42,-5.7,1.49),(0,-8.14,1.23),(0,.45,1.32),(0,.4,1.04),50,40),
]
for marker in list(scene.timeline_markers):
    scene.timeline_markers.remove(marker)
for start,end,label,begin,finish,target,landing,lens,final in shots:
    first,last = round(start*60)+1,round(end*60)+1
    camera = bpy.data.objects.new(label,bpy.data.cameras.new(label))
    scene.collection.objects.link(camera)
    camera.data.sensor_width = 36
    camera.rotation_mode = 'QUATERNION'
    for frame in [first,last]:
        phase = int(frame==last)
        camera.location = (begin,finish)[phase]
        direction = Vector((target,landing)[phase])-camera.location
        camera.rotation_quaternion = direction.to_track_quat('-Z','Y')
        camera.data.lens = (lens,final)[phase]
        camera.keyframe_insert(data_path='location',frame=frame)
        camera.keyframe_insert(data_path='rotation_quaternion',frame=frame)
        camera.data.keyframe_insert(data_path='lens',frame=frame)
    scene.timeline_markers.new(label,frame=first).camera = camera
    if last<=scene.frame_end and not any(round(other[0]*60)+1==last for other in shots):
        scene.timeline_markers.new('全景',frame=last).camera = wide
scene.frame_set(1)
scene.camera = scene.timeline_markers[0].camera if scene.timeline_markers[0].frame==1 else scene.camera
folder = Path(__file__).resolve().parents[1]/'制作'
cuts = {marker.frame:marker.camera.name for marker in sorted(scene.timeline_markers,key=lambda item:item.frame) if marker.camera}
(folder/'动作'/version/'镜头.json').write_text(json.dumps(cuts,ensure_ascii=False,indent=2),encoding='utf8')
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(folder/f'复梦天使_分镜_60fps_{version}.blend'),compress=True)
print('Shots',len(scene.timeline_markers),flush=True)
