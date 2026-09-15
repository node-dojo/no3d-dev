"""Shared configuration sections in Preferences and optionally the HUD sidebar."""
import bpy
from . import config, runtime, preferences

FIELDS={
 'measurement':('target','measurement_source','units','precision','show_scale','show_name'),
 'interaction':('dimensions_during_edits','edit_tooltip_axes','edit_edge_space','edit_result_hold'),
 'attributes':('attribute_labels',),
 'elements':('print_bed','object_dimensions','dimension_tooltip','command_feedback','command_shortcuts','command_show_id','command_hold','command_corner','command_text_size','overlay_order'),
 'print':('bed_at_origin','bed_name','bed_dimensions'),
 'appearance':('font_path','font_weight','text_size','tracking','text_color','axis_letters','axis_colors','theme_axis_colors','x_color','y_color','z_color','match_bed_style','wire_color','bed_ok','bed_fail','line_width','tick_size','bracket_gap','full_edges','label_padding','label_backing','edge_text','cursor_offset','tooltip_spacing','column_gap','clip_margin','edge_stability','label_limit','bed_line_width','bed_text_size','dimensions_text_size','tooltip_text_size'),
}

class NU3DS_UL_bookmarks(bpy.types.UIList):
    def draw_item(self,c,layout,data,item,icon,active_data,active_propname,index):
        layout.label(text=item.label,icon='PINNED' if item.pinned else 'PRESET')

def prop(layout,settings,name):
    row=layout.row(align=True);row.prop(settings,name)
    row.operator('wm.nu3ds_reset_setting',text='',icon='LOOP_BACK').setting=name

def draw_section(section,layout,c):
    session=config.session(c)
    if session is None:return
    s=session.settings
    if section=='states':draw_states(layout,c);return
    if section=='diagnostics':
        layout.prop(c.window_manager.nu3ds,'diagnostics')
        layout.label(text=f'Draw handlers: {len(runtime.handlers)} · errors: {len(runtime.errors)}')
        layout.label(text=f'Last world draw: {runtime.last_ms:.2f} ms')
        layout.label(text='Bookmark library: '+str(config.library_path()))
        layout.operator('wm.nu3ds_authoring_workspace',text='Authoring Workspace',icon='WORKSPACE')
        layout.operator('view3d.nu3ds_temporary_hide',text='Temporarily Hide (hold shortcut)')
        return
    if section=='attributes' and c.area.type=='VIEW_3D' and c.mode=='EDIT_MESH':
        from . import attributes
        attributes.draw_controls(layout,c)
    elif section=='attributes':layout.label(text='Select mesh elements in Edit Mode to author attributes.')
    for name in FIELDS.get(section,()):
        # Sidebar quick actions keep their stable shortcut-capable operators.
        action={'dimensions_during_edits':'view3d.nu3ds_toggle_during_edits','command_feedback':'view3d.nu3ds_toggle_commands','bed_at_origin':'view3d.nu3ds_toggle_bed_origin'}.get(name)
        if action and c.area.type=='VIEW_3D':layout.operator(action,depress=getattr(s,name))
        else:prop(layout,s,name)
        if name=='font_path':
            if not s.font_path:layout.label(text='Doto · bundled variable font')
            for axis in session.font_controls:
                row=layout.row(align=True);row.prop(axis,'value',text=axis.label+' ('+axis.tag+')')
                row.operator('wm.nu3ds_reset_setting',text='',icon='LOOP_BACK').setting='FONT_AXIS:'+axis.tag
            if session.font_error:layout.label(text=session.font_error,icon='ERROR')
    if section=='measurement':
        if s.measurement_source=='FINAL':layout.label(text='Curves: control hull bounds',icon='INFO')
        if c.mode=='EDIT_MESH':layout.label(text='Edit Mode measures editable base mesh',icon='INFO')
    if section=='appearance':layout.operator('wm.nu3ds_reset_setting',text='Reset Working Configuration').setting='ALL'

def draw_states(layout,c):
    r=config.ensure(c)
    layout.template_list('NU3DS_UL_bookmarks','',r,'bookmarks',r,'index',rows=4)
    row=layout.row(align=True);row.operator('wm.nu3ds_bookmark',text='Bookmark Current',icon='ADD').action='SAVE';row.operator('wm.nu3ds_bookmark',text='Restore Deleted',icon='RECOVER_LAST').action='RESTORE'
    if r.bookmarks:
        b=r.bookmarks[min(r.index,len(r.bookmarks)-1)]
        row=layout.row(align=True);row.operator('wm.nu3ds_recall',text='Recall').state_id=b.state_id
        for action,label in [('UPDATE','Update'),('DUPLICATE','Duplicate')]:op=row.operator('wm.nu3ds_bookmark',text=label);op.action=action;op.state_id=b.state_id
        row=layout.row(align=True)
        for action,icon in [('RENAME','GREASEPENCIL'),('PIN','PINNED'),('UP','TRIA_UP'),('DOWN','TRIA_DOWN'),('DELETE','TRASH')]:op=row.operator('wm.nu3ds_bookmark',text='',icon=icon);op.action=action;op.state_id=b.state_id
    row=layout.row(align=True);row.operator('wm.nu3ds_import_states',text='Import',icon='IMPORT');row.operator('wm.nu3ds_export_states',text='Export',icon='EXPORT')

class NU3DS_PT_main(bpy.types.Panel):
    bl_label='NO3D Hud Overlays';bl_idname='NU3DS_PT_main';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='HUD'
    def draw(self,c):
        r=config.ensure(c);s=config.session(c);layout=self.layout
        row=layout.row(align=True);row.operator('wm.nu3ds_toggle',text='Visible' if s.visible else 'Show HUD',depress=s.visible);row.operator('wm.nu3ds_hide',text='Hide All',icon='HIDE_ON')
        row=layout.row(align=True);row.operator('wm.nu3ds_choose_state',text='States',icon='PRESET');op=row.operator('wm.nu3ds_peek',text='Peek XYZ');op.hide=False;op.state_id=''
        layout.operator('view3d.nu3ds_open_preferences',icon='PREFERENCES')
        if r.error:layout.label(text=r.error,icon='ERROR')

class SectionPanel:
    bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='HUD';bl_parent_id='NU3DS_PT_main'
    @classmethod
    def poll(cls,c):return hasattr(c.window_manager,'nu3ds') and preferences.promoted(c,cls.section)
    def draw(self,c):draw_section(self.section,self.layout,c)

PANELS=tuple(type('NU3DS_PT_'+key,(SectionPanel,bpy.types.Panel),{'__module__':__name__,'bl_idname':'NU3DS_PT_'+key,'bl_label':label,'section':key}) for key,label,_ in preferences.SECTIONS)
CLASSES=(NU3DS_UL_bookmarks,NU3DS_PT_main,*PANELS)
