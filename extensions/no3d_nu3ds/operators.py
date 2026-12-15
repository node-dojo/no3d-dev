"""Native shortcut-capable actions; no automatic key bindings."""
import json
import time
import re
import bpy
from bpy.props import StringProperty, EnumProperty, BoolProperty, IntProperty
from bpy_extras.io_utils import ImportHelper, ExportHelper
from . import config, runtime, activity, commands


def recall(context,state_id):
    r=config.ensure(context);s=config.session(context)
    if s is None:raise ValueError('Recall a Nu3ds state in a 3D View')
    bookmark=next((b for b in r.bookmarks if b.state_id==state_id),None)
    if bookmark is None:raise ValueError('That Nu3ds bookmark no longer exists')
    values=json.loads(bookmark.config_json)
    # Validate the entire known configuration before replacing the working copy.
    test=r.sessions.add()
    try:config.apply(test.settings,values)
    finally:r.sessions.remove(len(r.sessions)-1)
    for key in config.fields():s.settings.property_unset(key)
    config.apply(s.settings,values);s.extras=json.dumps({k:v for k,v in values.items() if k not in config.fields()});s.state_id=state_id;s.visible=True
    config.redraw(context=context)

class NU3DS_OT_toggle(bpy.types.Operator):
    bl_idname='wm.nu3ds_toggle';bl_label='Toggle Nu3ds';bl_description='Show or hide the current viewport configuration'
    @classmethod
    def poll(cls,c):return config.session(c) is not None
    def execute(self,c):
        s=config.session(c);s.visible=not s.visible;config.redraw(context=c);return {'FINISHED'}

class NU3DS_OT_bed_origin(bpy.types.Operator):
    bl_idname='view3d.nu3ds_toggle_bed_origin';bl_label='Plate at Scene Origin'
    bl_description='Toggle between a fixed plate centered at world origin (surface Z=0) and a plate following the measured target'
    @classmethod
    def poll(cls,c):return config.session(c) is not None
    def execute(self,c):
        settings=config.session(c).settings
        settings.bed_at_origin=not settings.bed_at_origin
        return {'FINISHED'}

class NU3DS_OT_during_edits(bpy.types.Operator):
    bl_idname='view3d.nu3ds_toggle_during_edits';bl_label='Dimensions During Edits'
    bl_description='Temporarily show full dimension context during editing operations; tooltip can show changed axes or all XYZ'
    @classmethod
    def poll(cls,c):return config.session(c) is not None
    def execute(self,c):
        s=config.session(c);s.settings.dimensions_during_edits=not s.settings.dimensions_during_edits
        activity.states.pop(s.key,None)
        activity.poll()
        return {'FINISHED'}

class NU3DS_OT_commands(bpy.types.Operator):
    bl_idname='view3d.nu3ds_toggle_commands';bl_label='Command Feedback'
    bl_description='Show command names and optional shortcut diagnostics in this viewport'
    @classmethod
    def poll(cls,c):return config.session(c) is not None
    def execute(self,c):
        s=config.session(c);s.settings.command_feedback=not s.settings.command_feedback
        commands.records.pop(s.key,None);commands.poll();return {'FINISHED'}

class NU3DS_OT_command_observer(bpy.types.Operator):
    bl_idname='wm.nu3ds_command_observer';bl_label='Nu3ds Command Observer';bl_options={'INTERNAL'}
    token:IntProperty(options={'SKIP_SAVE'})
    def invoke(self,c,event):
        self.window_key=c.window.as_pointer();self.timer=c.window_manager.event_timer_add(.05,window=c.window)
        c.window_manager.modal_handler_add(self);return {'RUNNING_MODAL'}
    def finish(self,c):
        if self.timer:c.window_manager.event_timer_remove(self.timer);self.timer=None
    def modal(self,c,event):
        watcher=commands.watchers.get(self.window_key)
        if not watcher or watcher['token']!=self.token or c.window.as_pointer()!=self.window_key:
            self.finish(c);return {'FINISHED','PASS_THROUGH'}
        try:commands.input_event(c,event)
        except Exception:
            # A diagnostic overlay must never interrupt Blender's input dispatch.
            runtime.record_error('command feedback')
        return {'PASS_THROUGH'}
    def cancel(self,c):self.finish(c)

class NU3DS_OT_edit_cursor(bpy.types.Operator):
    bl_idname='wm.nu3ds_edit_cursor';bl_label='Nu3ds Edit Cursor Observer';bl_options={'INTERNAL'}
    token:IntProperty(options={'SKIP_SAVE'})
    def invoke(self,c,event):
        self.window_key=c.window.as_pointer();self.timer=c.window_manager.event_timer_add(.05,window=c.window)
        activity.mouse[self.window_key]=(event.mouse_x,event.mouse_y)
        c.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}
    def finish(self,c):
        if self.timer:c.window_manager.event_timer_remove(self.timer);self.timer=None
    def modal(self,c,event):
        entry=activity.observers.get(self.window_key)
        if not entry or entry['token']!=self.token or c.window.as_pointer()!=self.window_key:
            self.finish(c);return {'FINISHED','PASS_THROUGH'}
        if event.type in {'MOUSEMOVE','INBETWEEN_MOUSEMOVE'}:
            activity.mouse[self.window_key]=(event.mouse_x,event.mouse_y)
        return {'PASS_THROUGH'}
    def cancel(self,c):self.finish(c)

class NU3DS_OT_hide(bpy.types.Operator):
    bl_idname='wm.nu3ds_hide';bl_label='Hide All Nu3ds';bl_description='Hide persistent and temporary Nu3ds in every viewport; preserve bookmarks'
    def execute(self,c):runtime.hide_all(c);return {'FINISHED'}

class NU3DS_OT_recall(bpy.types.Operator):
    bl_idname='wm.nu3ds_recall';bl_label='Recall Nu3ds State'
    state_id:StringProperty(name='State ID')
    @classmethod
    def poll(cls,c):return config.session(c) is not None
    def execute(self,c):
        try:recall(c,self.state_id)
        except Exception as e:self.report({'ERROR'},str(e));return {'CANCELLED'}
        return {'FINISHED'}

class NU3DS_OT_bookmark(bpy.types.Operator):
    bl_idname='wm.nu3ds_bookmark';bl_label='Bookmark Nu3ds State'
    action:EnumProperty(items=[(s,s.replace('_',' ').title(),'') for s in ['SAVE','UPDATE','DUPLICATE','RENAME','UP','DOWN','PIN','DELETE','RESTORE']],default='SAVE')
    state_id:StringProperty()
    label:StringProperty(name='Name')
    def invoke(self,c,event):
        if self.action=='RENAME':
            r=config.ensure(c);b=next((b for b in r.bookmarks if b.state_id==self.state_id),None)
            if b:self.label=b.label
            return c.window_manager.invoke_props_dialog(self)
        return self.execute(c)
    def execute(self,c):
        r=config.ensure(c);s=config.session(c);before=config.document(r);previous_state=s.state_id if s else None;previous_index=r.index
        try:
            if r.error:raise ValueError(r.error)
            index=next((i for i,b in enumerate(r.bookmarks) if b.state_id==self.state_id),-1)
            bookmark=r.bookmarks[index] if index>=0 else None
            if self.action=='SAVE':
                if s is None:raise ValueError('Bookmark a state in a 3D View')
                labels=[b.label for b in r.bookmarks]+[row.get('label','') for row in json.loads(r.trash_json)]
                numbers=[int(match.group(1)) for label in labels if (match:=re.fullmatch(r'Nu3d State (\d+)',label))]
                b=r.bookmarks.add();b.state_id=config.new_id();b.label=f'Nu3d State {max(numbers,default=0)+1:03d}';b.config_json=json.dumps(config.encode(s.settings,json.loads(s.extras)));s.state_id=b.state_id;r.index=len(r.bookmarks)-1
            elif self.action=='RESTORE':
                trash=json.loads(r.trash_json)
                if not trash:raise ValueError('No deleted bookmark to restore')
                row=trash.pop();r.trash_json=json.dumps(trash);b=r.bookmarks.add();b.state_id=row['id'];b.label=row['label'];b.config_json=json.dumps(row['config']);b.pinned=row.get('pinned',True)
            elif bookmark is None:raise ValueError('Select an existing bookmark')
            elif self.action=='UPDATE':
                if s is None:raise ValueError('Update from a 3D View')
                bookmark.config_json=json.dumps(config.encode(s.settings,json.loads(s.extras)))
            elif self.action=='DUPLICATE':
                values=(bookmark.label,bookmark.config_json,bookmark.pinned);b=r.bookmarks.add();b.state_id=config.new_id();b.label=values[0]+' copy';b.config_json=values[1];b.pinned=values[2];r.index=len(r.bookmarks)-1
            elif self.action=='RENAME':bookmark.label=self.label.strip() or bookmark.label
            elif self.action in {'UP','DOWN'}:
                dest=max(0,min(len(r.bookmarks)-1,index+(-1 if self.action=='UP' else 1)));r.bookmarks.move(index,dest);r.index=dest
            elif self.action=='PIN':bookmark.pinned=not bookmark.pinned
            elif self.action=='DELETE':
                trash=json.loads(r.trash_json);trash.append(before['states'][index]);r.trash_json=json.dumps(trash);r.bookmarks.remove(index);r.index=max(0,min(r.index,len(r.bookmarks)-1))
            config.save(r)
        except Exception as e:
            config.populate(r,before['states']);r.trash_json=json.dumps(before['trash']);r.index=previous_index
            if s is not None:s.state_id=previous_state
            self.report({'ERROR'},str(e));return {'CANCELLED'}
        config.redraw(context=c);return {'FINISHED'}

class NU3DS_OT_reset(bpy.types.Operator):
    bl_idname='wm.nu3ds_reset_setting';bl_label='Reset Nu3ds Setting'
    setting:StringProperty()
    def execute(self,c):
        s=config.session(c)
        if s is None:return {'CANCELLED'}
        if self.setting.startswith('FONT_AXIS:'):
            axis=next((a for a in s.font_controls if a.tag==self.setting.split(':',1)[1]),None)
            if axis is None:return {'CANCELLED'}
            axis.value=axis.default
        elif self.setting in config.fields():s.settings.property_unset(self.setting)
        elif self.setting=='ALL':
            for key in config.fields():s.settings.property_unset(key)
        else:return {'CANCELLED'}
        config.redraw(context=c);return {'FINISHED'}

class TemporaryInteraction:
    """Independent peek/hide leases; hiding never changes persistent visibility."""
    temporary_hide=False
    @classmethod
    def poll(cls,c):return bool(c.area and c.area.type=='VIEW_3D' and c.mode in {'OBJECT','EDIT_MESH'})
    def invoke(self,c,event):
        s=config.session(c);self.key=s.key;self.epoch=runtime.epoch;self.area=c.area;self.window=c.window;self.mode=c.mode;self.workspace=c.workspace
        self.is_hide=self.temporary_hide or getattr(self,'hide',False)
        self.temporary_state='' if self.is_hide else getattr(self,'state_id','')
        self.lane=(self.key,'hide' if self.is_hide else 'peek')
        if self.lane in runtime.interactions:return {'CANCELLED'}
        self.token=object();self.timer=None
        self.before=(config.encode(s.settings,json.loads(s.extras)),s.visible,s.state_id)
        if self.temporary_state:
            try:recall(c,self.temporary_state)
            except Exception as e:self.report({'ERROR'},str(e));return {'CANCELLED'}
        runtime.interactions[self.lane]=self.token
        self.trigger=event.type;self.timed=event.type in {'LEFTMOUSE','RIGHTMOUSE','RET','NUMPAD_ENTER','SPACE','NONE'};self.deadline=time.monotonic()+3
        if self.is_hide:runtime.suppressed[self.key]=self.token
        else:runtime.peeks[self.key]={'mouse':(event.mouse_region_x,event.mouse_region_y)}
        self.timer=c.window_manager.event_timer_add(.1,window=c.window);c.window_manager.modal_handler_add(self);config.redraw(context=c);return {'RUNNING_MODAL'}
    def finish(self,c):
        owned=runtime.interactions.get(self.lane) is self.token
        if owned:
            runtime.interactions.pop(self.lane,None)
            if self.is_hide:
                if runtime.suppressed.get(self.key) is self.token:runtime.suppressed.pop(self.key,None)
            else:runtime.peeks.pop(self.key,None)
        if self.timer:c.window_manager.event_timer_remove(self.timer);self.timer=None
        r=getattr(c.window_manager,'nu3ds',None)
        s=next((s for s in r.sessions if s.key==self.key),None) if r else None
        if owned and s and runtime.epoch==self.epoch and self.temporary_state:
            values,visible,state_id=self.before
            config.apply(s.settings,values);s.extras=json.dumps({k:v for k,v in values.items() if k not in config.fields()});s.state_id=state_id;s.visible=visible
        config.redraw(context=c)
    def modal(self,c,event):
        stop=(runtime.epoch!=self.epoch or runtime.interactions.get(self.lane) is not self.token or c.window!=self.window or c.workspace!=self.workspace or c.mode!=self.mode or event.type in {'WINDOW_DEACTIVATE','ESC'} or (not self.timed and event.type==self.trigger and event.value=='RELEASE') or (self.timed and time.monotonic()>self.deadline))
        if event.type=='TIMER' and self.key not in {f'{w.as_pointer()}:{a.as_pointer()}' for w in c.window_manager.windows for a in w.screen.areas}:stop=True
        if stop:self.finish(c);return {'FINISHED','PASS_THROUGH'}
        if event.type=='MOUSEMOVE' and not self.is_hide and c.area==self.area:
            runtime.peeks[self.key]={'mouse':(event.mouse_region_x,event.mouse_region_y)};self.area.tag_redraw()
        return {'PASS_THROUGH'}
    def cancel(self,c):self.finish(c)

class NU3DS_OT_peek(TemporaryInteraction,bpy.types.Operator):
    bl_idname='wm.nu3ds_peek';bl_label='Peek Dimensions';bl_description='Object Mode: hold a bound key for object dimensions; Edit Mode keeps native selection tools'
    @classmethod
    def poll(cls,c):return bool(c.area and c.area.type=='VIEW_3D' and c.mode=='OBJECT')
    state_id:StringProperty(name='Temporary state ID',options={'SKIP_SAVE'})
    hide:BoolProperty(default=False,options={'SKIP_SAVE','HIDDEN'})  # Legacy bindings remain supported.

class NU3DS_OT_temporary_hide(TemporaryInteraction,bpy.types.Operator):
    bl_idname='view3d.nu3ds_temporary_hide';bl_label='Temporarily Hide Nu3ds'
    bl_description='Suppress all Nu3ds in this viewport while held, including Peek XYZ; release restores the current display'
    temporary_hide=True

class NU3DS_OT_export(bpy.types.Operator,ExportHelper):
    bl_idname='wm.nu3ds_export_states';bl_label='Export Nu3ds Bookmarks';filename_ext='.json'
    filter_glob:StringProperty(default='*.json',options={'HIDDEN'})
    def execute(self,c):
        try:
            from pathlib import Path
            Path(self.filepath).write_text(json.dumps(config.document(config.ensure(c)),indent=2))
        except Exception as e:self.report({'ERROR'},str(e));return {'CANCELLED'}
        return {'FINISHED'}

class NU3DS_OT_import(bpy.types.Operator,ImportHelper):
    bl_idname='wm.nu3ds_import_states';bl_label='Import Nu3ds Bookmarks'
    filter_glob:StringProperty(default='*.json',options={'HIDDEN'})
    def execute(self,c):
        r=config.ensure(c);before=config.document(r)
        try:
            from pathlib import Path
            rows=config.validate_document(json.loads(Path(self.filepath).read_text()))
            # Validate all known settings before changing the library.
            for row in rows:
                test=r.sessions.add()
                try:config.apply(test.settings,row['config'])
                finally:r.sessions.remove(len(r.sessions)-1)
            ids={b.state_id for b in r.bookmarks}
            for row in rows:
                b=r.bookmarks.add();b.state_id=config.new_id() if row['id'] in ids else row['id'];ids.add(b.state_id);b.label=row['label'];b.config_json=json.dumps(row['config']);b.pinned=row.get('pinned',True)
            config.save(r)
        except Exception as e:config.populate(r,before['states']);self.report({'ERROR'},str(e));return {'CANCELLED'}
        return {'FINISHED'}

class NU3DS_OT_workspace(bpy.types.Operator):
    bl_idname='wm.nu3ds_authoring_workspace';bl_label='Open Nu3ds Authoring'
    @classmethod
    def poll(cls,c):return bool(c.area and c.area.type=='VIEW_3D')
    go_back:BoolProperty(default=False)
    def execute(self,c):
        r=config.ensure(c)
        if self.go_back:
            previous=bpy.data.workspaces.get(r.previous_workspace)
            if previous:c.window.workspace=previous
            return {'FINISHED'}
        settings=config.encode(config.session(c).settings) if c.area and c.area.type=='VIEW_3D' else {}
        existing=next((w for w in bpy.data.workspaces if w.get('no3d_nu3ds_authoring')),None)
        if not c.workspace.get('no3d_nu3ds_authoring'):r.previous_workspace=c.workspace.name
        if existing:c.window.workspace=existing
        else:
            before=set(bpy.data.workspaces);bpy.ops.workspace.duplicate()
            fresh=next((w for w in bpy.data.workspaces if w not in before),None)
            if fresh is None:self.report({'ERROR'},'Blender could not create a workspace');return {'CANCELLED'}
            fresh.name='Nu3ds Authoring';fresh['no3d_nu3ds_authoring']=True;c.window.workspace=fresh
        # Defer layout edits until Blender has switched workspace/screens.
        window=c.window
        def arrange():
            if window.workspace.get('no3d_nu3ds_authoring'):
                areas=sorted(window.screen.areas,key=lambda a:a.width*a.height,reverse=True)
                if areas:
                    a=areas[0];a.type='VIEW_3D';a.spaces.active.show_region_ui=True
                    with bpy.context.temp_override(window=window,area=a):
                        s=config.session(bpy.context);config.apply(s.settings,settings);s.visible=True
                    for region in a.regions:
                        if region.type=='UI':
                            try:region.active_panel_category='HUD'
                            except Exception:pass
                for a in window.screen.areas:a.tag_redraw()
            # Categories become available after the first layout draw.
            def focus_sidebar():
                if window.workspace.get('no3d_nu3ds_authoring'):
                    for area in window.screen.areas:
                        if area.type=='VIEW_3D':
                            for region in area.regions:
                                if region.type=='UI':region.active_panel_category='HUD'
                            area.tag_redraw()
                return None
            bpy.app.timers.register(focus_sidebar,first_interval=.2)
            return None
        bpy.app.timers.register(arrange,first_interval=.1)
        return {'FINISHED'}

class NU3DS_OT_choose(bpy.types.Operator):
    bl_idname='wm.nu3ds_choose_state';bl_label='Choose Nu3ds State'
    def invoke(self,c,event):
        def draw(menu,context):
            for b in config.ensure(context).bookmarks:menu.layout.operator('wm.nu3ds_recall',text=b.label).state_id=b.state_id
            menu.layout.separator();menu.layout.operator('wm.nu3ds_hide')
        c.window_manager.popup_menu(draw,title='Nu3ds States');return {'FINISHED'}

CLASSES=(NU3DS_OT_toggle,NU3DS_OT_bed_origin,NU3DS_OT_during_edits,NU3DS_OT_commands,NU3DS_OT_command_observer,NU3DS_OT_edit_cursor,NU3DS_OT_hide,NU3DS_OT_recall,NU3DS_OT_bookmark,NU3DS_OT_reset,NU3DS_OT_peek,NU3DS_OT_temporary_hide,NU3DS_OT_export,NU3DS_OT_import,NU3DS_OT_workspace,NU3DS_OT_choose)
