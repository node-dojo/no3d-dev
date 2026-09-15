"""Fixed world plate, containment, target-free rendering and saved-state acceptance."""
import bpy,sys,os,tempfile
from pathlib import Path
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'extensions'))
import no3d_nu3ds as addon
with tempfile.TemporaryDirectory() as temp:
 os.environ['NO3D_NU3DS_LIBRARY']=str(Path(temp)/'states.json')
 addon.register()
 try:
  c=bpy.context;area=next(a for a in c.screen.areas if a.type=='VIEW_3D');region=next(r for r in area.regions if r.type=='WINDOW')
  with c.temp_override(area=area,region=region):
   session=addon.config.session(c);settings=session.settings
   session.visible=True;settings.print_bed=True
   scene=c.scene;scene.unit_settings.system='METRIC';scene.unit_settings.scale_length=.001
   obj=c.active_object;obj.location=(20,35,10);obj.rotation_euler=(.4,.3,.2);c.view_layer.update()
   data=addon.measure.snapshot(c,settings)
   following=addon.measure.plate(data,scene,settings)
   assert following['fits'] and abs(following['points'][0].z-data['low'].z)<1e-6
   assert bpy.ops.view3d.nu3ds_toggle_bed_origin()=={'FINISHED'}
   fixed=addon.measure.plate(data,scene,settings)
   assert fixed['points'][0]==Vector((-128,-128,0))
   assert fixed['points'][7]==Vector((128,128,256)) and fixed['fits']
   boundary={'low':Vector((-128,-128,0)),'high':Vector((128,128,256))}
   assert addon.measure.plate(boundary,scene,settings)['fits']
   # Translation and selection changes cannot reposition the plate.
   for location in [(200,35,10),(20,35,-10),(20,35,300)]:
    obj.location=location;c.view_layer.update();data=addon.measure.snapshot(c,settings)
    bed=addon.measure.plate(data,scene,settings)
    assert bed['points']==fixed['points'] and bed['fits'] is False
   settings.target='SELECTION';obj.select_set(False);c.view_layer.objects.active=None
   assert addon.measure.snapshot(c,settings) is None
   addon.runtime.invalidate()
   frame=addon.runtime.frame();assert frame is not None and frame[3] is None
   bed=addon.measure.plate(None,scene,settings)
   assert bed['points']==fixed['points'] and bed['fits'] is None
   # Dispatcher renders the independent bed while skipping bounds-based elements.
   calls=[];old=addon.runtime.elements.copy()
   try:
    addon.runtime.elements.clear()
    for name in addon.config.ELEMENTS:
     addon.runtime.register_element(addon.runtime.Element(name,('OBJECT',),('bounds',),screen=lambda *args,n=name:calls.append(n)))
    addon.runtime.draw_elements(frame,'screen')
    assert calls==['print_bed'],calls
   finally:addon.runtime.elements.clear();addon.runtime.elements.update(old)
   scene.unit_settings.scale_length=1
   assert (addon.measure.plate(None,scene,settings)['points'][7]-Vector((.128,.128,.256))).length<1e-6
   scene.unit_settings.system='NONE';assert addon.measure.plate(None,scene,settings) is None
   # Bookmark save/recall and registration reload retain the fixed setting.
   assert bpy.ops.wm.nu3ds_bookmark(action='SAVE')=={'FINISHED'}
   ident=session.state_id
   bpy.ops.view3d.nu3ds_toggle_bed_origin();assert not settings.bed_at_origin
   assert addon.measure.plate(None,scene,settings) is None
   bpy.ops.wm.nu3ds_recall(state_id=ident);assert settings.bed_at_origin
  addon.unregister();addon.register()
  with c.temp_override(area=area,region=region):
   bpy.ops.wm.nu3ds_recall(state_id=ident)
   assert addon.config.session(c).settings.bed_at_origin
   bpy.ops.wm.nu3ds_recall(state_id='starter-print')
   assert not addon.config.session(c).settings.bed_at_origin
  print('NU3DS_ORIGIN_PLATE_OK: fixed coordinates, world containment, no target, units, dispatch, bookmarks, reload, legacy states')
 finally:addon.unregister()
