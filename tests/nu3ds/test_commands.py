"""Context lookup and transient lifecycle; factory Blender background test."""
import bpy,sys,os,tempfile,json
from pathlib import Path
from types import SimpleNamespace
root=Path(__file__).resolve().parents[2];sys.path.insert(0,str(root/'extensions'))
with tempfile.TemporaryDirectory() as temp:
 os.environ['NO3D_NU3DS_LIBRARY']=str(Path(temp)/'states.json')
 import no3d_nu3ds as addon
 addon.register()
 try:
  c=bpy.context;area=next(a for a in c.screen.areas if a.type=='VIEW_3D');region=next(r for r in area.regions if r.type=='WINDOW')
  with c.temp_override(area=area,region=region):
   s=addon.config.session(c);s.visible=True;s.settings.command_feedback=True
   addon.commands.poll()
   event=SimpleNamespace(type='F18',value='PRESS',ctrl=False,alt=False,shift=False,oskey=False,key_modifier='NONE',mouse_x=region.x+region.width//2,mouse_y=region.y+region.height//2,is_repeat=False,unicode='')
   kc=c.window_manager.keyconfigs.user
   objmap=kc.keymaps.get('Object Mode');meshmap=kc.keymaps.get('Mesh')
   first=objmap.keymap_items.new('transform.translate','F18','PRESS');second=objmap.keymap_items.new('transform.rotate','F18','PRESS')
   mesh=meshmap.keymap_items.new('mesh.select_all','F18','PRESS')
   addon.commands.input_event(c,event);assert addon.commands.read(s.key)['label']=='2 possible bindings'
   assert {r['id'] for r in addon.commands.bindings(c,event)}=={'transform.translate','transform.rotate'}
   # Real stale shortcut: Blender raises KeyError when its operator has no RNA.
   missing=objmap.keymap_items.new('rtools.projectsettings','F17','PRESS')
   event.type='F17'
   assert addon.commands.operator_info('rtools.projectsettings')==('rtools.projectsettings',None)
   candidates=addon.commands.bindings(c,event)
   assert len(candidates)==1 and candidates[0]['id']=='rtools.projectsettings' and not candidates[0]['available']
   addon.commands.input_event(c,event)
   assert addon.commands.read(s.key)['status']=='Unavailable here'
   # Even a failing third-party poll remains an unavailable candidate.
   from unittest.mock import patch
   def failing_poll():raise ValueError('QA foreign poll failure')
   with patch.object(addon.commands,'operator_info',return_value=('Broken Poll',SimpleNamespace(poll=failing_poll))):
    assert not addon.commands.bindings(c,event)[0]['available']
   # An unforeseen observer failure still passes the original key to Blender.
   wp=c.window.as_pointer();addon.commands.watchers[wp]={'token':123}
   fake=SimpleNamespace(window_key=wp,token=123)
   with patch.object(addon.commands,'input_event',side_effect=ValueError('QA observer failure')), patch.object(addon.runtime,'record_error') as diagnostic:
    assert addon.operators.NU3DS_OT_command_observer.modal(fake,c,event)=={'PASS_THROUGH'}
    diagnostic.assert_called_once_with('command feedback')
   addon.commands.watchers.pop(wp)
   event.type='F18'
   addon.commands.input_event(c,event);assert addon.commands.read(s.key)['label']=='2 possible bindings'
   bpy.ops.object.mode_set(mode='EDIT')
   assert {r['id'] for r in addon.commands.bindings(c,event)}=={'mesh.select_all'}
   bpy.ops.object.mode_set(mode='OBJECT')
   first.ctrl=True;event.ctrl=False;assert not addon.commands.matches(first,event)
   event.ctrl=True;assert addon.commands.matches(first,event)
   first.active=False;assert not addon.commands.matches(first,event)
   event.type='WINDOW_DEACTIVATE';addon.commands.input_event(c,event);assert not addon.commands.records
   first.active=True;event.type='F18';event.ctrl=False
   addon.commands.input_event(c,event)
   saved=addon.config.encode(s.settings)
   assert 'command_feedback' in saved and 'command_hold' in saved
   # Simulate workspace identity transition without editing a user's workspace.
   wp=c.window.as_pointer();addon.commands.windows[wp]['scope']=None
   addon.commands.poll();assert not addon.commands.records
   # Two enabled viewports: input feedback belongs only to its source area.
   other=next(a for a in c.screen.areas if a.type=='PROPERTIES');other.type='VIEW_3D'
   other_region=next(r for r in other.regions if r.type=='WINDOW')
   with c.temp_override(area=other,region=other_region):
    second_session=addon.config.session(c);second_session.visible=True;second_session.settings.command_feedback=True
   addon.commands.poll();addon.commands.input_event(c,event)
   assert s.key in addon.commands.records and second_session.key not in addon.commands.records
   other.type='PROPERTIES';addon.commands.poll()
   # Reload clears transient pointers, records and timer ownership.
   addon.unregister();addon.register()
   assert not addon.commands.records and not addon.commands.watchers
  print('NU3DS_COMMANDS_OK: missing RNA and failing poll recovery, ambiguity, mode-specific maps, modifiers, inactive keys, focus/workspace reset, configuration, two-viewport isolation and reload')
 finally:addon.unregister()
