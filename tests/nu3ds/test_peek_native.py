"""Native GUI key-event regression; run with --factory-startup --enable-event-simulate."""
import bpy,sys,os,json,traceback,tempfile
from pathlib import Path
from zipfile import ZipFile
root=Path(__file__).resolve().parents[2]
(root/'.local/nu3ds').mkdir(parents=True,exist_ok=True)
old=os.environ.get('NU3DS_PEEK_BASELINE')=='1'
temp=tempfile.TemporaryDirectory()
os.environ['NO3D_NU3DS_LIBRARY']=str(Path(temp.name)/'bookmarks.json')
if old:
 package=Path(temp.name)/'no3d_nu3ds';package.mkdir()
 with ZipFile(root/'dist/no3d_nu3ds-0.3.1.zip') as z:z.extractall(package)
 sys.path.insert(0,temp.name)
else:sys.path.insert(0,str(root/'extensions'))
import no3d_nu3ds as addon
addon.register();bpy.context.preferences.view.show_splash=False
w=bpy.context.window;area=next(a for a in w.screen.areas if a.type=='VIEW_3D');region=next(r for r in area.regions if r.type=='WINDOW')
with bpy.context.temp_override(window=w,area=area,region=region):
 s=addon.config.session(bpy.context);s.visible=True;s.settings.dimensions_during_edits=False
key=s.key
km=bpy.context.window_manager.keyconfigs.addon.keymaps.new(name='Window',space_type='EMPTY')
p=km.keymap_items.new('wm.nu3ds_peek','F6','PRESS')
if old:p.properties.hide=False;p.properties.state_id=''
h=km.keymap_items.new('wm.nu3ds_peek' if old else 'view3d.nu3ds_temporary_hide','F7','PRESS')
if old:h.properties.hide=True
checks=[];steps=[]
def emit(kind,value='PRESS'):
 w.event_simulate(type=kind,value=value,x=region.x+region.width//2,y=region.y+region.height//2)
def expect(peek,hidden,note):
 assert bool(addon.runtime.peeks.get(key))==peek,(note,'peek',addon.runtime.peeks)
 if not old:assert bool(addon.runtime.suppressed.get(key))==hidden,(note,'hide',addon.runtime.suppressed)
 with bpy.context.temp_override(window=w,area=area,region=region):
  assert (addon.runtime.frame() is None)==hidden,(note,'draw suppression')
 assert s.visible,(note,'persistent visibility changed')
 checks.append(note)
def press(kind):steps.append(lambda:emit(kind))
def release(kind):steps.append(lambda:emit(kind,'RELEASE'))
def check(p,h,n):steps.append(lambda:expect(p,h,n))
if old:
 press('F6');press('F7')
 def baseline():
  assert key in addon.runtime.peeks and key in addon.runtime.interactions and s.visible
  checks.append('REPRODUCED: distinct F6/F7 bindings; temporary hide cancels while Peek is held')
 steps.append(baseline);release('F7');release('F6')
else:
 for label,first,second,release_first,release_second in [('peek-hide-hide-peek','F6','F7','F7','F6'),('peek-hide-peek-hide','F6','F7','F6','F7'),('hide-peek-peek-hide','F7','F6','F6','F7'),('hide-peek-hide-peek','F7','F6','F7','F6')]:
  press(first);check(first=='F6',first=='F7',label+': first held')
  press(second);check(True,True,label+': both held')
  release(release_first);check(release_first=='F7',release_first=='F6',label+': first release')
  release(release_second);check(False,False,label+': all released')
 # Escape ends both leases; Hide All wins over all subsequent releases.
 press('F6');press('F7');press('ESC');release('ESC');check(False,False,'Escape clears both leases')
 press('F6');press('F7')
 steps.append(lambda:addon.runtime.hide_all(bpy.context));release('F6');release('F7')
 def all_hidden():
  assert not addon.runtime.peeks and not addon.runtime.suppressed and not addon.runtime.interactions and not s.visible
  checks.append('Hide All stays hidden after held-key releases');s.visible=True
 steps.append(all_hidden)
 # Temporary bookmarked state and hide have independent restoration.
 def state_binding():
  item=km.keymap_items.new('wm.nu3ds_peek','F9','PRESS');item.properties.state_id='starter-print';item.properties.hide=False
 steps.append(state_binding);press('F9');press('F7')
 def state_held():
  expect(True,True,'Temporary state remains suppressed while Hide is held');assert s.settings.print_bed
 steps.append(state_held);release('F9')
 def state_restored():
  expect(False,True,'Releasing temporary state leaves Hide held');assert not s.settings.print_bed
 steps.append(state_restored);release('F7');check(False,False,'Temporary state and Hide restore independently')
 # Remembered legacy action properties must not turn Peek into Hide or recall a stale state.
 def legacy_history():
  last=bpy.context.window_manager.operator_properties_last('wm.nu3ds_peek')
  if last:last.hide=True;last.state_id='nonexistent'
 steps.append(legacy_history);press('F6');check(True,False,'Peek ignores remembered action properties');release('F6')
 # Existing legacy hide bindings still work and suppress a concurrently held Peek.
 def legacy_binding():
  legacy=km.keymap_items.new('wm.nu3ds_peek','F8','PRESS');legacy.properties.hide=True;legacy.properties.state_id=''
 steps.append(legacy_binding);press('F8');press('F6');check(True,True,'Legacy hide binding remains supported');release('F8');check(True,False,'Legacy hide release reveals held peek');release('F6');check(False,False,'Legacy sequence cleans up')
 def cleanup():
  assert not addon.runtime.peeks and not addon.runtime.suppressed and not addon.runtime.interactions
  assert not [o for o in w.modal_operators if o and 'nu3ds' in o.bl_idname.lower()]
  assert not addon.runtime.errors
  checks.append('No remaining interaction/modal handlers or draw errors')
 steps.append(cleanup)
index=0
out=root/'.local/nu3ds'/('peek-hide-baseline.json' if old else 'peek-hide-native.json')
def tick():
 global index
 try:
  if index<len(steps):steps[index]();index+=1;return .25
  out.write_text(json.dumps({'checks':checks,'version':addon.bl_info['version'],'passed':True},indent=2))
 except Exception:
  out.write_text(json.dumps({'checks':checks,'step':index,'error':traceback.format_exc(),'passed':False},indent=2))
 bpy.ops.wm.quit_blender()
bpy.app.timers.register(tick,first_interval=2)
