import bpy, json
bpy.ops.wm.open_mainfile(filepath=r'E:\MMD\制作\第一幕预演.blend')
report={}
for name in ('德蕾琪娜皮肤_mesh','艾尔妲皮肤_mesh','林德薇恩皮肤_mesh'):
 obj=bpy.data.objects[name]
 mats=[]
 for m in obj.data.materials:
  if not m: continue
  nodes=[]
  if m.use_nodes:
   for n in m.node_tree.nodes:
    rec={'type':n.bl_idname,'name':n.name}
    if n.type=='BSDF_PRINCIPLED':
     rec['inputs']={s.name: str(s.default_value) for s in n.inputs if hasattr(s,'default_value') and s.name in ['Base Color','Alpha','Roughness','Metallic']}
    if n.type=='TEX_IMAGE': rec['image']=n.image.filepath if n.image else None
    if n.type=='BSDF': rec['inputs']={s.name:str(s.default_value) for s in n.inputs if hasattr(s,'default_value')}
    nodes.append(rec)
  mats.append({'name':m.name,'nodes':nodes})
 report[name]={'verts':len(obj.data.vertices),'polys':len(obj.data.polygons),'materials':mats}
print(json.dumps(report,ensure_ascii=False,indent=2))
