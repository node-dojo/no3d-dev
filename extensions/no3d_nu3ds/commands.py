"""Passive command evidence and explicitly limited standard-keymap lookup."""
import time
import bpy
from . import config

records={}
windows={}
watchers={}
serial=0
history=None
INTERNAL={'wm.nu3ds_command_observer','wm.nu3ds_edit_cursor'}
MODE_MAP={'OBJECT':'Object Mode','EDIT_MESH':'Mesh','EDIT_CURVE':'Curve','EDIT_SURFACE':'Curve','EDIT_TEXT':'Font','EDIT_ARMATURE':'Armature','POSE':'Pose','EDIT_LATTICE':'Lattice','EDIT_METABALL':'Metaball','SCULPT':'Sculpt','SCULPT_CURVES':'Sculpt Curves','PAINT_WEIGHT':'Weight Paint','PAINT_VERTEX':'Vertex Paint','PAINT_TEXTURE':'Image Paint','PARTICLE':'Particle'}
MODIFIERS={'LEFT_SHIFT','RIGHT_SHIFT','LEFT_CTRL','RIGHT_CTRL','LEFT_ALT','RIGHT_ALT','OSKEY','LEFT_OSKEY','RIGHT_OSKEY'}


def identifier(op):return op.bl_idname.lower().replace('_ot_','.')

def operator_info(name):
    try:
        root,leaf=name.split('.',1);op=getattr(getattr(bpy.ops,root),leaf)
        return op.get_rna_type().name,op
    except (AttributeError,KeyError,ReferenceError,RuntimeError,TypeError,ValueError):return name,None


def modals(window):
    result={}
    for op in window.modal_operators:
        if op is None:continue
        try:
            name=identifier(op)
            if name not in INTERNAL:result[op.as_pointer()]=name
        except ReferenceError:continue
    return result


def shortcut(event):
    modifiers=[label for attr,label in [('ctrl','Ctrl'),('alt','Alt'),('shift','Shift'),('oskey','Cmd')] if getattr(event,attr,False)]
    label={'LEFTMOUSE':'Left Mouse','RIGHTMOUSE':'Right Mouse','MIDDLEMOUSE':'Middle Mouse','RET':'Enter','SPACE':'Space'}.get(event.type,event.type.replace('_',' ').title() if len(event.type)>1 else event.type)
    return ' + '.join([*modifiers,label])


def matches(item,event):
    if not item.active or item.type!=event.type or item.value not in {event.value,'ANY'}:return False
    if not item.any:
        for name in ('shift','ctrl','alt','oskey'):
            wanted=getattr(item,name)
            if wanted!=-1 and bool(wanted)!=bool(getattr(event,name,False)):return False
    key_modifier=getattr(item,'key_modifier','NONE')
    if key_modifier not in {'NONE',getattr(event,'key_modifier','NONE')}:return False
    return True


def bindings(c,event):
    """Candidates, never a reconstruction of Blender's dispatch priority."""
    names={MODE_MAP.get(c.mode),'Object Non-modal','3D View','3D View Generic','Window','Screen','Frames'}
    if c.mode.startswith('EDIT_') and c.mode not in MODE_MAP:names.discard('Object Non-modal')
    kc=c.window_manager.keyconfigs.user
    rows=[];seen=set()
    for km in kc.keymaps:
        if km.name not in names or km.is_modal:continue
        for item in km.keymap_items:
            if not matches(item,event) or item.idname in INTERNAL:continue
            label,op=operator_info(item.idname)
            try:available=bool(op and op.poll())
            except Exception:available=False  # Third-party poll callbacks must not break input observation.
            key=(item.idname,label,available)
            if key in seen:continue
            seen.add(key);rows.append({'id':item.idname,'label':label,'available':available,'map':km.name})
    return rows


def clear():
    global serial,history
    serial+=1;records.clear();windows.clear();watchers.clear();history=None


def read(key):
    row=records.get(key)
    if row and (row.get('active') or time.monotonic()<row['until']):return row
    return None


def target(c,event):
    for area in c.window.screen.areas:
        if area.type!='VIEW_3D' or not (area.x<=event.mouse_x<area.x+area.width and area.y<=event.mouse_y<area.y+area.height):continue
        key=f'{c.window.as_pointer()}:{area.as_pointer()}'
        s=next((s for s in c.window_manager.nu3ds.sessions if s.key==key),None)
        if not s or not s.visible or not s.settings.command_feedback or not area.spaces.active.overlay.show_overlays:return None
        region=next((r for r in area.regions if r.x<=event.mouse_x<r.x+r.width and r.y<=event.mouse_y<r.y+r.height),None)
        return area,region,s
    return None


def input_event(c,event):
    wp=c.window.as_pointer();state=windows.get(wp)
    if state is None:return
    if event.type=='WINDOW_DEACTIVATE':
        state['input']=None
        for key in list(records):
            if key.startswith(str(wp)+':'):records.pop(key,None)
        return
    if event.value!='PRESS' or event.type in MODIFIERS or getattr(event,'is_repeat',False):return
    if event.type.startswith('TIMER') or event.type in {'MOUSEMOVE','INBETWEEN_MOUSEMOVE'}:return
    hit=target(c,event)
    if hit is None:
        state['input']=None;return
    area,region,s=hit
    mouse=event.type.endswith('MOUSE') or event.type.startswith('NDOF_')
    if not region or (region.type!='WINDOW' and not mouse):return
    if c.mode=='EDIT_TEXT' and getattr(event,'unicode','') and not (event.ctrl or event.alt or event.oskey):return
    now=time.monotonic()
    # Inputs during another modal belong to that modal (X, numeric entry, etc.).
    if state.get('active') and state['active'][2] not in {'wm.nu3ds_peek','view3d.nu3ds_temporary_hide'}:
        return
    with bpy.context.temp_override(window=c.window,area=area,region=region):
        candidates=bindings(bpy.context,event) if not mouse and region.type=='WINDOW' else []
        context=bpy.context.mode.replace('_',' ').title()
    captured={'key':s.key,'shortcut':shortcut(event),'time':now,'candidates':candidates,'context':context}
    state['input']=captured
    if mouse or not s.settings.command_shortcuts:return
    available=[r for r in candidates if r['available']]
    if len(available)==1:label=available[0]['label'];name=available[0]['id'];status='Binding found'
    elif available:label=f'{len(available)} possible bindings';name='';status='Lookup'
    elif candidates:label=candidates[0]['label'];name=candidates[0]['id'];status='Unavailable here'
    else:label='No match in checked keymaps';name='';status='Lookup'
    records[s.key]={'label':label,'id':name,'status':status,'shortcut':captured['shortcut'],'context':context,'active':False,'until':now+s.settings.command_hold}
    area.tag_redraw()


def observed(state,name,status,now,active=False):
    entry=state.get('input')
    if not entry or now-entry['time']>1:return None
    key=entry['key'];label,_=operator_info(name)
    # Only credit a key to an observed command when its binding ID agrees.
    key_text=entry['shortcut'] if any(r['id']==name for r in entry['candidates']) else ''
    row={'label':label,'id':name,'status':status,'shortcut':key_text,'context':entry['context'],'active':active,'until':now+state.get('hold',1.5)}
    records[key]=row
    return key


def poll():
    global serial,history
    wm=bpy.context.window_manager
    if not wm or not hasattr(wm,'nu3ds'):return .05
    if not records and not windows and not watchers and not any(
            s.visible and s.settings.command_feedback for s in wm.nu3ds.sessions):
        history=None
        return .25
    now=time.monotonic();live=set();active_windows=set()
    retained=[(op.as_pointer(),identifier(op)) for op in wm.operators if op]
    current_history=set(retained)
    new_history=[] if history is None else [(p,n) for p,n in retained if (p,n) not in history and n not in INTERNAL]
    history=current_history
    for window in wm.windows:
        sessions=[]
        for area in window.screen.areas:
            key=f'{window.as_pointer()}:{area.as_pointer()}'
            s=next((s for s in wm.nu3ds.sessions if s.key==key),None)
            if area.type=='VIEW_3D' and s and s.visible and s.settings.command_feedback and area.spaces.active.overlay.show_overlays:
                live.add(key);sessions.append((area,s))
        if not sessions:continue
        wp=window.as_pointer();active_windows.add(wp);ops=modals(window)
        scope=(window.workspace.as_pointer(),window.screen.as_pointer())
        state=windows.get(wp)
        if state is None or state.get('scope')!=scope:
            state={'previous':set(ops),'input':None,'active':None,'scope':scope};windows[wp]=state
            for key in list(records):
                if key.startswith(str(wp)+':'):records.pop(key,None)
        if state.get('input'):
            match=next((s for a,s in sessions if s.key==state['input']['key']),None)
            if match:state['hold']=match.settings.command_hold
            else:state['input']=None
        new_ops=[(ptr,name) for ptr,name in ops.items() if ptr not in state['previous']]
        for ptr,name in reversed(new_ops):
            key=observed(state,name,'Active',now,True)
            if key:state['active']=(ptr,key,name)
        if state['active']:
            ptr,key,name=state['active']
            if ptr not in ops:
                row=records.get(key)
                if row:row.update(active=False,status='Ended',until=now+state.get('hold',1.5))
                state['active']=None
        state['previous']=set(ops)
        token_signature=frozenset(ops)
        watcher=watchers.get(wp)
        if not bpy.app.background and (not watcher or watcher['signature']!=token_signature):
            serial+=1;watchers[wp]={'token':serial,'signature':token_signature}
            area,s=sessions[0];region=next((r for r in area.regions if r.type=='WINDOW'),None)
            if region:
                try:
                    with bpy.context.temp_override(window=window,area=area,region=region):bpy.ops.wm.nu3ds_command_observer('INVOKE_DEFAULT',token=serial)
                except RuntimeError:watchers.pop(wp,None)
        for area,s in sessions:
            if s.key in records:area.tag_redraw()
    # History is global: associate only with the most recent captured input.
    eligible=[s for wp,s in windows.items() if wp in active_windows and s.get('input') and not s.get('active')]
    state=max(eligible,key=lambda s:s['input']['time'],default=None)
    if state:
        for ptr,name in new_history:observed(state,name,'Executed',now)
    for key in list(records):
        if key not in live or not read(key):records.pop(key,None)
    for wp in set(watchers)-active_windows:watchers.pop(wp,None);windows.pop(wp,None)
    return .05


def register():
    if not bpy.app.background and not bpy.app.timers.is_registered(poll):bpy.app.timers.register(poll,first_interval=.05,persistent=True)


def unregister():
    clear()
    if bpy.app.timers.is_registered(poll):bpy.app.timers.unregister(poll)
