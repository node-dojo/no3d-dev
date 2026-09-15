"""Operation lifetime, optional tooltip filtering, editable bounds and cleanup."""
import bpy,bmesh,sys,tempfile,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'extensions'))
import no3d_nu3ds as addon
from no3d_nu3ds.activity import ChangeTracker

t=ChangeTracker();op={(1,'transform.resize')}
def step(dims,ops=(),now=0,completed=None,sig='object'):
 return t.update(sig,dims,tuple(f'{v:.2f}' for v in dims),ops,completed,now,.4)
assert step((2,3,4))==()
assert step((2,3,4),op,.1)==()
assert step((4,3,4),op,.2)==(0,)
assert step((4,3,4),op,5)==(0,) # Pause stays active.
assert step((4,6,8),op,6)==(0,1,2)
assert step((4,6,8),(),6.1,1)==(0,1,2)
assert step((4,6,8),(),6.6,1)==()
# Cancel hides immediately; selection/mode changes establish a fresh baseline.
assert step((4,6,8),op,7,1)==()
assert step((8,6,8),op,7.1,1)==(0,)
assert step((4,6,8),(),7.2,1)==()
assert step((100,100,100),(),8,1,'other')==()
assert step((110,100,100),(),8.1,2,'other')==(0,) # Completed instant operator.
assert step((120,100,100),(),9,2,'other')==(0,) # Numeric field edit without a new operator.
assert step((120,100,100),(),9.5,2,'other')==()

with tempfile.TemporaryDirectory() as temp:
 os.environ['NO3D_NU3DS_LIBRARY']=str(Path(temp)/'states.json')
 addon.register()
 try:
  c=bpy.context;area=next(a for a in c.screen.areas if a.type=='VIEW_3D');region=next(r for r in area.regions if r.type=='WINDOW')
  with c.temp_override(area=area,region=region):
   s=addon.config.session(c);s.visible=True
   assert bpy.ops.view3d.nu3ds_toggle_during_edits()=={'FINISHED'}
   s.settings.edit_tooltip_axes='ALL'
   assert bpy.ops.wm.nu3ds_bookmark(action='SAVE')=={'FINISHED'}
   ident=s.state_id;s.settings.dimensions_during_edits=False;s.settings.edit_tooltip_axes='CHANGED'
   bpy.ops.wm.nu3ds_recall(state_id=ident)
   assert s.settings.dimensions_during_edits and s.settings.edit_tooltip_axes=='ALL'
   obj=c.active_object;obj.scale=(2,3,4)
   bpy.ops.object.mode_set(mode='EDIT');bm=bmesh.from_edit_mesh(obj.data)
   before=addon.measure.snapshot(c,s.settings,edit_mesh=True)
   assert tuple(before['dims'])==(4,6,8)
   for v in bm.verts:
    if v.co.x>0:v.co.x+=1
   bmesh.update_edit_mesh(obj.data)
   after=addon.measure.snapshot(c,s.settings,edit_mesh=True)
   assert tuple(after['dims'])==(6,6,8)
   assert after['warning']=='Editable base mesh'
   # Full context goes to boundaries; changed axes are a separate tooltip concern.
   addon.activity.states[s.key]={'active':True,'axes':(0,),'data':after}
   s.settings.edit_tooltip_axes='CHANGED';frame=addon.runtime.frame()
   assert frame[3]['during_edit_active'] and frame[3]['tooltip_axes']==(0,)
   assert 'axis_mask' not in frame[3]
   s.settings.edit_tooltip_axes='ALL';assert addon.runtime.frame()[3]['tooltip_axes']==(0,1,2)
   addon.activity.clear();assert addon.runtime.frame()[3]['during_edit_active'] is False
   addon.runtime.peeks[s.key]={'mouse':(10,10)}
   assert 'during_edit_active' not in addon.runtime.frame()[3] # Explicit peek bypasses quiet mode.
   addon.runtime.hide_all(c);assert not addon.activity.states and not addon.activity.observers and not s.visible
   bpy.ops.object.mode_set(mode='OBJECT')
  print('NU3DS_ACTIVITY_OK: lifetime, pause, confirm/cancel, selection, instant edits, mesh bounds, full boundary context, tooltip choices, bookmark and hide')
 finally:addon.unregister()

# Native edge-label relevance: preserve selected static edges and add connected
# unselected edges during transforms; native flag is restored after our mode ends.
addon.register()
try:
 c=bpy.context;area=next(a for a in c.screen.areas if a.type=='VIEW_3D')
 with c.temp_override(area=area,region=next(r for r in area.regions if r.type=='WINDOW')):
  c.view_layer.objects.active=c.scene.objects.get('Cube');obj=c.active_object
  obj.select_set(True);bpy.ops.object.mode_set(mode='EDIT')
  c.tool_settings.mesh_select_mode=(False,False,True)
  bm=bmesh.from_edit_mesh(obj.data)
  for f in bm.faces:f.select_set(False)
  for e in bm.edges:e.select_set(False)
  for v in bm.verts:v.select_set(False)
  face=max(bm.faces,key=lambda f:f.calc_center_median().x);face.select_set(True);bm.select_flush_mode()
  bmesh.update_edit_mesh(obj.data)
  s=addon.config.session(c);s.visible=True;s.settings.dimensions_during_edits=True
  assert len(addon.measure.edit_edges(c,s.settings,False))==4
  assert len(addon.measure.edit_edges(c,s.settings,True))==8
  s.settings.edit_edge_space='LOCAL';local=[x[2] for x in addon.measure.edit_edges(c,s.settings,False)]
  s.settings.edit_edge_space='WORLD';world=[x[2] for x in addon.measure.edit_edges(c,s.settings,False)]
  assert local!=world
  overlay=c.space_data.overlay;overlay.show_extra_edge_length=True
  addon.activity.poll();assert not overlay.show_extra_edge_length
  s.settings.dimensions_during_edits=False;addon.activity.poll();assert overlay.show_extra_edge_length
  # Manual native re-enable takes over; Nu3ds must not fight or duplicate it.
  s.settings.dimensions_during_edits=True;addon.activity.poll()
  overlay.show_extra_edge_length=True;addon.activity.poll()
  assert not addon.activity.states[s.key]['draw_edges']
  addon.activity.clear();assert overlay.show_extra_edge_length
  bpy.ops.object.mode_set(mode='OBJECT')
 print('NU3DS_NATIVE_EDGE_BEHAVIOR_OK: 4 selected static edges, 8 during transform, units/scale, native overlay restoration and override')
finally:addon.unregister()
