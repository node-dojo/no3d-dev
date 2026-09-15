"""Run with Blender --factory-startup --background --python-exit-code 1."""
import os,sys,tempfile,json,math
from pathlib import Path
import bpy
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'extensions'))
with tempfile.TemporaryDirectory() as temp:
 os.environ['NO3D_NU3DS_LIBRARY']=str(Path(temp)/'bookmarks.json')
 import no3d_nu3ds as addon
 addon.register()
 try:
  area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D');region=next(r for r in area.regions if r.type=='WINDOW')
  with bpy.context.temp_override(area=area,region=region):
   c=bpy.context;r=addon.config.ensure(c);s=addon.config.session(c);obj=c.active_object
   c.scene.unit_settings.system='METRIC';c.scene.unit_settings.scale_length=.001;c.scene.unit_settings.length_unit='MILLIMETERS'
   obj.scale=(2,3,4);obj.rotation_euler=(.3,.4,.7);c.view_layer.update()
   data=addon.measure.snapshot(c,s.settings)
   assert all(abs(a-b)<1e-5 for a,b in zip(data['dims'],obj.dimensions)),(data['dims'],obj.dimensions)
   assert addon.measure.format_length(10,c.scene,s.settings)=='10.00 mm'
   s.settings.units='IN';assert addon.measure.format_length(25.4,c.scene,s.settings)=='1.00 in'
   bed=addon.measure.plate(data,c.scene,s.settings);assert abs((bed['points'][1]-bed['points'][0]).length-256)<1e-3
   c.scene.unit_settings.scale_length=1;bed=addon.measure.plate(data,c.scene,s.settings);assert abs((bed['points'][1]-bed['points'][0]).length-.256)<1e-5
   c.scene.unit_settings.system='NONE';assert addon.measure.plate(data,c.scene,s.settings) is None
   assert addon.measure.format_length(10,c.scene,s.settings)=='10.00 BU'
   # ID and settings isolation; newly created vectors serialize as JSON arrays.
   s.settings.text_size=19;s.settings.wire_color=(.1,.2,.3,.4)
   assert bpy.ops.wm.nu3ds_bookmark(action='SAVE')=={'FINISHED'}
   assert r.bookmarks[-1].label=='Nu3d State 001'
   state_id=r.bookmarks[-1].state_id
   s.settings.text_size=28
   assert bpy.ops.wm.nu3ds_bookmark(action='RENAME',state_id=state_id,label='My Measure')=={'FINISHED'}
   assert bpy.ops.wm.nu3ds_bookmark(action='UP',state_id=state_id)=={'FINISHED'}
   assert bpy.ops.wm.nu3ds_recall(state_id=state_id)=={'FINISHED'}
   assert s.settings.text_size==19 and s.visible
   assert bpy.ops.wm.nu3ds_bookmark(action='DUPLICATE',state_id=state_id)=={'FINISHED'}
   assert len({b.state_id for b in r.bookmarks})==len(r.bookmarks)
   assert bpy.ops.wm.nu3ds_bookmark(action='DELETE',state_id=state_id)=={'FINISHED'}
   assert bpy.ops.wm.nu3ds_bookmark(action='RESTORE')=={'FINISHED'}
   assert bpy.ops.wm.nu3ds_recall(state_id=state_id)=={'FINISHED'}
   s.extras=json.dumps({'future_element':{'enabled':True}})
   assert bpy.ops.wm.nu3ds_bookmark(action='UPDATE',state_id=state_id)=={'FINISHED'}
   doc=json.loads(addon.config.library_path().read_text());assert next(b for b in doc['states'] if b['id']==state_id)['config']['future_element']=={'enabled':True}
   assert bpy.ops.wm.nu3ds_hide()=={'FINISHED'} and not s.visible
   # Modifier bounds follow evaluated geometry; signed scale stays readable.
   obj.rotation_euler=(0,0,0);obj.scale=(-2,3,4)
   mod=obj.modifiers.new('Measured array','ARRAY');mod.count=3
   c.view_layer.update();data=addon.measure.snapshot(c,s.settings)
   assert all(abs(a-b)<1e-4 for a,b in zip(data['dims'],obj.dimensions))
   assert data['scale'][0]<0
   obj.modifiers.remove(mod)
   # Selection aggregation and deletion invalidate targets without stale bounds.
   bpy.ops.mesh.primitive_cube_add(size=2,location=(20,0,0));other=c.active_object;obj.select_set(True)
   s.settings.target='SELECTION';c.view_layer.update()
   data=addon.measure.snapshot(c,s.settings)
   assert abs(data['dims'].x-23)<1e-4,data['dims']
   other.hide_set(True);assert '1 objects' in addon.measure.snapshot(c,s.settings)['name']
   other.hide_set(False);bpy.data.objects.remove(other,do_unlink=True)
   s.settings.target='ACTIVE';c.view_layer.objects.active=None
   assert addon.measure.snapshot(c,s.settings) is None
   c.view_layer.objects.active=obj
   bpy.ops.object.mode_set(mode='EDIT');assert addon.measure.snapshot(c,s.settings) is None
   bpy.ops.object.mode_set(mode='OBJECT')
   # Import preserves supported and future settings and never reuses an ID.
   exported=Path(temp)/'export.json'
   assert bpy.ops.wm.nu3ds_export_states(filepath=str(exported))=={'FINISHED'}
   old_count=len(r.bookmarks)
   assert bpy.ops.wm.nu3ds_import_states(filepath=str(exported))=={'FINISHED'}
   assert len(r.bookmarks)==old_count*2
   assert len({b.state_id for b in r.bookmarks})==len(r.bookmarks)
   # Failed writes preserve both the library and the working state's identity.
   old_doc=addon.config.document(r);old_id=s.state_id
   save=addon.config.save
   def fail_save(*args):raise OSError('Intentional write failure')
   addon.config.save=fail_save
   try:
    try:result=bpy.ops.wm.nu3ds_bookmark(action='SAVE')
    except RuntimeError:result={'CANCELLED'}
    assert result=={'CANCELLED'}
    assert addon.config.document(r)==old_doc and s.state_id==old_id
   finally:addon.config.save=save
   # Fonts are released by path on disable; missing fonts fall back safely.
   font=Path('/System/Library/Fonts/Helvetica.ttc')
   if font.exists():
    s.settings.font_path=str(font);addon.runtime.typography.housekeeping(c.window_manager,immediate=True);assert addon.runtime.font(s.settings)>0
   s.settings.font_path='/missing/font.ttf';assert addon.runtime.font(s.settings)==0
   # A bookmark retains settings across reload; no duplicate handlers remain.
   saved_count=len(r.bookmarks)
  addon.unregister();addon.register()
  with bpy.context.temp_override(area=area,region=region):
   r=addon.config.ensure(bpy.context);assert len(r.bookmarks)==saved_count
   assert bpy.ops.wm.nu3ds_recall(state_id=state_id)=={'FINISHED'}
   assert addon.config.session(bpy.context).settings.text_size==19
   assert len(addon.runtime.handlers)==2
  print('NU3DS_TEST_OK: object bounds, units, bed size, stable IDs, persistence, working-copy isolation, modifiers, selection, import/export, failed-write recovery, fonts, reload')
 finally:addon.unregister()
