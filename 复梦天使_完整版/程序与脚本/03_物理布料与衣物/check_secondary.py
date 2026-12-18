import json
import sys
from pathlib import Path

import bpy
import numpy as np

tools = Path(__file__).resolve().parent
sys.path.insert(0, str(tools))
import dance_physics as physics


def measure(arm, frames):
    motion = physics._Motion(arm, frames)
    mesh = bpy.context.scene.objects[arm.name[:-4] + '_mesh']
    names, joints, *_ = physics._rig(arm, mesh, motion)
    scale = arm.parent.parent.scale.x * 1000
    results = {}
    for kind, anchor in [('hair', '頭'), ('skirt', '下半身')]:
        parents = {int(row[0]) for name, row in zip(names, joints) if physics._kind(name) == kind}
        rotation, offset = motion.transform(anchor)
        tips = []
        for index, name in enumerate(names):
            if physics._kind(name) != kind or index in parents:
                continue
            tip = motion.point(name, joints[index, 5:8] - joints[index, 2:5])
            local = physics._rotate(rotation.swapaxes(1, 2), tip - offset)
            tips.append(local * scale)
        if not tips:
            raise ValueError((arm.name, kind, len(names), len(parents)))
        points = np.stack(tips)
        assert np.isfinite(points).all()
        results[kind] = {'tips': len(tips)}
        for label, start, stop in [('full', 1, 11446), ('relay', 1801, 1980),
                                   ('together', 6031, 6120), ('hops', 8461, 8640)]:
            clip = points[:, start - 1:stop]
            displacement = np.linalg.norm(clip - clip.mean(axis=1, keepdims=True), axis=2)
            results[kind][label] = round(float(np.percentile(displacement, 95)), 2)
    return results


scene = bpy.context.scene
assert scene['dance_version'] in range(9,18) and scene.frame_end == 11446
frames = np.arange(1, scene.frame_end + 1)
results = {arm.name: measure(arm, frames) for arm in scene.objects
           if arm.type == 'ARMATURE' and arm.name.endswith('皮肤_arm')}
assert len(results) == 3
edition = {11:'第十一版',12:'第十二版',13:'第十三版',14:'第十四版',15:'第十五版',
           16:'第十六版',17:'第十七版'}.get(scene['dance_version'],'第十版')
output = tools.parent / '制作' / '动作' / edition / f"摆幅毫米_v{scene['dance_version']}.json"
output.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf8')
print(results)
