"""Disposable GUI renderer checks; never run inside a user's modeling process."""
import bpy,sys,os,json,math
from pathlib import Path
from mathutils import Vector,Quaternion
assert '--factory-startup' in sys.argv
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'extensions'))
output=root/'.local/nu3ds/visual-tests';output.mkdir(parents=True,exist_ok=True)
os.environ['NO3D_NU3DS_LIBRARY']=str(output/'bookmarks.json')
import no3d_nu3ds as addon
addon.register()
c=bpy.context;area=next(a for a in c.screen.areas if a.type=='VIEW_3D');region=next(r for r in area.regions if r.type=='WINDOW')
c.scene.unit_settings.system='METRIC';c.scene.unit_settings.scale_length=.001;c.scene.unit_settings.length_unit='MILLIMETERS'
c.preferences.view.show_splash=False
cube=c.active_object;cube.name='Cube · 60 × 60 × 60';cube.scale=(30,30,30)
for obj in list(c.scene.objects):
 if obj.type in {'CAMERA','LIGHT'}:bpy.data.objects.remove(obj,do_unlink=True)
with c.temp_override(area=area,region=region):
 bpy.ops.wm.nu3ds_recall(state_id='starter-both')
 s=addon.config.session(c);s.settings.text_size=18;s.settings.bed_dimensions=(160,160,160)
 area.spaces.active.region_3d.view_distance=250
 area.spaces.active.region_3d.view_location=(0,0,0)
 area.spaces.active.show_region_ui=False
 area.spaces.active.overlay.show_floor=False
 area.spaces.active.overlay.show_axis_x=False;area.spaces.active.overlay.show_axis_y=False
 addon.runtime.typography.housekeeping(c.window_manager,immediate=True)
# Reuse the actual WIP asset and the user's shown input values.
sys.path.insert(0,str(Path(__file__).parent))
from asset_fixture import append_spike_ball
asset_path=os.environ['NU3DS_SPIKE_ASSET']
spike=append_spike_ball(asset_path)
spike.hide_set(True);spike.select_set(False);cube.select_set(True);c.view_layer.objects.active=cube
results=[];stage=0

def redraw():
 area.tag_redraw();bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=2)

def capture():
 global stage
 label=('cube','spike-ball-asset','zoomed-tooltip','variable-font','font-controls')[stage]
 bpy.ops.screen.screenshot(filepath=str(output/(label+'.png')))
 with c.temp_override(area=area,region=region):
  session=addon.config.session(c);data=addon.measure.snapshot(c,session.settings)
  results.append({'view':label,'values':addon.measure.dimension_values(data,c.scene,session.settings),'errors':list(addon.runtime.errors),'font_axes':json.loads(session.settings.font_variations),'asset_source':asset_path if stage>0 else None})
 stage+=1
 if stage==1:
  cube.hide_set(True);cube.select_set(False);spike.hide_set(False);spike.select_set(True);c.view_layer.objects.active=spike
 elif stage==2:
  area.spaces.active.region_3d.view_distance=48
  with c.temp_override(area=area,region=region):
   session=addon.config.session(c);addon.runtime.peeks[session.key]={'mouse':(150,region.height-150)}
 elif stage==3:
  area.spaces.active.region_3d.view_distance=250
  with c.temp_override(area=area,region=region):
   session=addon.config.session(c);session.settings.font_variations=json.dumps({'wght':725,'ROND':0})
  addon.runtime.typography.housekeeping(c.window_manager,immediate=True)
 elif stage==4:
  addon.runtime.peeks.clear()
  area.spaces.active.show_region_ui=True
  bpy.utils.unregister_class(addon.ui.NU3DS_PT_style)
  addon.ui.NU3DS_PT_style.bl_options=set()
  addon.ui.NU3DS_PT_style.bl_order=-1
  # Isolate the actual panel for a legible QA capture without changing source UI.
  addon.ui.NU3DS_PT_style.bl_parent_id=''
  addon.ui.NU3DS_PT_style.bl_category='Type QA'
  bpy.utils.register_class(addon.ui.NU3DS_PT_style)
  redraw()
  next(r for r in area.regions if r.type=='UI').active_panel_category='Type QA'
 else:
  (output/'results.json').write_text(json.dumps(results,indent=2))
  assert not addon.runtime.errors,addon.runtime.errors
  addon.unregister();bpy.ops.wm.quit_blender();return None
 redraw();return .8

def start():
 redraw();bpy.app.timers.register(capture,first_interval=.8);return None
bpy.app.timers.register(start,first_interval=1)
