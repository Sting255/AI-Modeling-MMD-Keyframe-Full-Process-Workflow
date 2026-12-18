import bpy
print('prefs addons:', list(bpy.context.preferences.addons.keys()))
for module in ('mmd_tools','bl_ext.user_default.mmd_tools','bl_ext.user_default.chery_stage'):
 try:
  bpy.ops.preferences.addon_enable(module=module)
  print('ENABLED',module)
 except Exception as e:
  print('FAILED',module,repr(e))
print('enabled:',list(bpy.context.preferences.addons.keys()))
