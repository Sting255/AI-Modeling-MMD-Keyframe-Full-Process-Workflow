import hashlib
import json
from pathlib import Path
import shutil
import sys

import bpy


folder = Path(sys.argv[sys.argv.index('--')+1]).resolve()
assets = folder/'assets'
assets.mkdir(parents=True,exist_ok=True)
materials = {mat.name:[mat.mmd_material.alpha,list(mat.mmd_material.diffuse_color)]
             for obj in bpy.context.scene.objects if obj.name.endswith('_mesh')
             for mat in obj.data.materials if mat}
(folder/'materials.json').write_text(json.dumps(materials, ensure_ascii=False),encoding='utf8')
if '--materials-only' in sys.argv:
    print('Exported materials',len(materials))
    sys.exit(0)
for image in bpy.data.images:
    if image.filepath:
        source = Path(bpy.path.abspath(image.filepath)).resolve(strict=True)
        name = hashlib.sha256(source.read_bytes()).hexdigest()+source.suffix.lower()
        shutil.copyfile(source,assets/name)
        image.filepath = '//assets/'+name
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(folder/'concert.blend'),copy=True,relative_remap=False,compress=True)
