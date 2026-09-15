"""Run in disposable Blender GUI with --factory-startup --enable-event-simulate."""
import bpy,sys,os,json,tempfile,traceback
from pathlib import Path
root=Path(__file__).resolve().parents[2];(root/'.local/nu3ds').mkdir(parents=True,exist_ok=True)
tmp=tempfile.TemporaryDirectory();os.environ['NO3D_NU3DS_LIBRARY']=str(Path(tmp.name)/'states.json')
sys.path.insert(0,str(root/'extensions'));import no3d_nu3ds as addon
addon.register();bpy.context.preferences.view.show_splash=False
calls=[]
class QA_OT_retained(bpy.types.Operator):
 bl_idname='wm.nu3ds_qa_retained';bl_label='QA Retained Command';bl_options={'REGISTER'}
 def execute(self,c):calls.append('retained');return {'FINISHED'}
class QA_OT_unretained(bpy.types.Operator):
 bl_idname='wm.nu3ds_qa_unretained';bl_label='QA Unretained Command'
 def execute(self,c):calls.append('unretained');return {'FINISHED'}
class QA_OT_unavailable(bpy.types.Operator):
 bl_idname='wm.nu3ds_qa_unavailable';bl_label='QA Unavailable Command'
 @classmethod
 def poll(cls,c):return False
 def execute(self,c):raise AssertionError('Unavailable command must not execute')
for cls in (QA_OT_retained,QA_OT_unretained,QA_OT_unavailable):bpy.utils.register_class(cls)
w=bpy.context.window;area=next(a for a in w.screen.areas if a.type=='VIEW_3D');region=next(r for r in area.regions if r.type=='WINDOW')
with bpy.context.temp_override(window=w,area=area,region=region):
 s=addon.config.session(bpy.context);s.visible=True;s.settings.command_feedback=True;s.settings.command_hold=.6;s.settings.command_show_id=True
 addon.runtime.typography.housekeeping(bpy.context.window_manager,immediate=True)
key=s.key
km=bpy.context.window_manager.keyconfigs.addon.keymaps.new(name='Window',space_type='EMPTY')
for name,eventtype in [('wm.nu3ds_qa_retained','F6'),('wm.nu3ds_qa_unretained','F7'),('wm.nu3ds_qa_unavailable','F8'),('rtools.projectsettings','F17'),('view3d.nu3ds_temporary_hide','F10'),('wm.nu3ds_peek','F11'),('view3d.nu3ds_toggle_commands','F12'),('wm.nu3ds_hide','F13')]:km.keymap_items.new(name,eventtype,'PRESS')
checks=[];steps=[]
def emit(kind,value='PRESS',**kw):w.event_simulate(type=kind,value=value,x=region.x+region.width//2,y=region.y+region.height//2,**kw)
def press(kind):steps.append(lambda:emit(kind))
def release(kind):steps.append(lambda:emit(kind,'RELEASE'))
def row():return addon.commands.read(key)
def expect(name,status,note):
 r=row();assert r and r['id']==name and r['status']==status,(note,r)
 checks.append(note)
def screenshot():
 bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=1)
 bpy.ops.screen.screenshot(filepath=str(root/'.local/nu3ds/command-feedback.png'))
press('G');release('G')
steps.append(lambda:expect('transform.translate','Active','G observes native Move'))
def key_label():assert row()['shortcut']=='G',row()
steps.append(key_label);press('X');release('X')
steps.append(lambda:expect('transform.translate','Active','X constrains Move instead of appearing as Delete'))
steps.append(screenshot)
steps.extend([lambda:None]*4)
steps.append(lambda:expect('transform.translate','Active','Active command remains visible during a pause'))
press('ESC');release('ESC')
steps.append(lambda:expect('transform.translate','Ended','Ending modal retains brief command feedback'))
steps.extend([lambda:None]*4)
def expired():assert row() is None;checks.append('Ended command expires')
steps.append(expired)
press('F17');release('F17');steps.append(lambda:expect('rtools.projectsettings','Unavailable here','Missing operator shortcut does not crash the observer'))
press('F6');release('F6');steps.append(lambda:expect('wm.nu3ds_qa_retained','Executed','Retained command executes after missing operator lookup'))
press('F7');release('F7');steps.append(lambda:expect('wm.nu3ds_qa_unretained','Binding found','Unretained action remains binding evidence only'))
press('F8');release('F8');steps.append(lambda:expect('wm.nu3ds_qa_unavailable','Unavailable here','Poll failure is distinguished from execution'))
press('F19');release('F19')
def unknown():assert row()['label']=='No match in checked keymaps' and row()['status']=='Lookup',row();checks.append('Unknown key reports limited lookup, not proven unassignment')
steps.append(unknown)
# Command-only frame does not require geometry.
def no_selection():
 global original
 original=bpy.context.view_layer.objects.active
 for ob in bpy.context.selected_objects:ob.select_set(False)
 bpy.context.view_layer.objects.active=None
steps.append(no_selection);press('F6');release('F6')
def no_bounds():
 expect('wm.nu3ds_qa_retained','Executed','Command works without an active object')
 with bpy.context.temp_override(window=w,area=area,region=region):assert addon.runtime.frame() is not None
 original.select_set(True);bpy.context.view_layer.objects.active=original
steps.append(no_bounds)
press('F10')
def suppressed():
 with bpy.context.temp_override(window=w,area=area,region=region):assert addon.runtime.frame() is None
 checks.append('Temporary Hide suppresses command feedback')
steps.append(suppressed);release('F10')
press('F11');press('G');release('G');steps.append(lambda:expect('transform.translate','Active','Native Move remains observable while Peek is held'));press('ESC');release('ESC');release('F11')
press('F12');release('F12')
def disabled():
 assert not s.settings.command_feedback and not addon.commands.watchers and not addon.commands.records
 checks.append('Toggle off removes observer and feedback')
steps.append(disabled)
# Reset/bookmark format carries command options without retaining transient rows.
def bookmark():
 with bpy.context.temp_override(window=w,area=area,region=region):
  s.settings.command_feedback=True;s.settings.command_corner='TOP_RIGHT'
  bpy.ops.wm.nu3ds_bookmark(action='SAVE')
  saved=s.state_id;s.settings.command_feedback=False;s.settings.command_corner='BOTTOM_LEFT'
  addon.operators.recall(bpy.context,saved)
  assert s.settings.command_feedback and s.settings.command_corner=='TOP_RIGHT'
 checks.append('Command options round-trip through bookmarks')
steps.append(bookmark);press('F13');release('F13')
def cleanup():
 assert not s.visible and not addon.commands.records and not addon.commands.watchers
 assert not [op for op in w.modal_operators if op and op.bl_idname=='WM_OT_nu3ds_command_observer']
 assert not addon.runtime.errors,addon.runtime.errors
 checks.append('Hide All cleans up observer and records; no draw errors')
steps.append(cleanup)
index=0
out=root/'.local/nu3ds/commands-native.json'
def tick():
 global index
 try:
  if index<len(steps):steps[index]();index+=1;return .2
  out.write_text(json.dumps({'passed':True,'checks':checks,'calls':calls},indent=2))
 except Exception:out.write_text(json.dumps({'passed':False,'checks':checks,'step':index,'row':row(),'error':traceback.format_exc()},indent=2))
 bpy.ops.wm.quit_blender()
bpy.app.timers.register(tick,first_interval=2)
