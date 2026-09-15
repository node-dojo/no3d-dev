"""Complete HUD editor and persistent sidebar presentation preferences."""
import bpy
from bpy.props import BoolProperty, EnumProperty
from . import config

SECTIONS=(('measurement','Measurements',True),('interaction','Interaction',True),
          ('attributes','Attribute Authoring',True),('elements','Overlay Elements',False),
          ('print','Print Plate',False),('appearance','Appearance',False),
          ('states','HUD States',False),('diagnostics','Diagnostics',False))

def get(context):
    entry=context.preferences.addons.get(__package__)
    return entry.preferences if entry else None

def promoted(context,section):
    prefs=get(context)
    default=next(default for key,_,default in SECTIONS if key==section)
    return getattr(prefs,'sidebar_'+section,default)

class NU3DS_Preferences(bpy.types.AddonPreferences):
    bl_idname=__package__
    section:EnumProperty(name='Configuration',items=[(key,label,'') for key,label,_ in SECTIONS]+[('sidebar','N-panel Contents','')],default='measurement')
    def draw(self,c):
        from . import ui
        layout=self.layout;r=config.ensure(c)
        layout.label(text='NO3D Hud Overlays')
        layout.prop(r,'preferences_target',text='Editing viewport')
        layout.label(text='Edits apply live to this viewport. Bookmark to retain a reusable state.')
        layout.prop(self,'section',text='Section')
        if self.section=='sidebar':
            layout.label(text='Show these sections in the HUD sidebar:')
            for key,label,_ in SECTIONS:layout.prop(self,'sidebar_'+key,text=label)
            layout.label(text='Hiding controls does not disable overlays or change saved HUD states.')
            return
        row=layout.row();row.label(text=dict((k,l) for k,l,_ in SECTIONS)[self.section])
        row.prop(self,'sidebar_'+self.section,text='Show in HUD sidebar')
        s=config.session(c)
        if s is None:
            layout.label(text='Choose an available 3D View above, or open Preferences from HUD.',icon='INFO')
            return
        ui.draw_section(self.section,layout,c)

for key,label,default in SECTIONS:
    NU3DS_Preferences.__annotations__['sidebar_'+key]=BoolProperty(name=label,default=default,update=config.redraw)

class NU3DS_OT_open_preferences(bpy.types.Operator):
    bl_idname='view3d.nu3ds_open_preferences';bl_label='Open HUD Preferences'
    @classmethod
    def poll(cls,c):return bool(c.area and c.area.type=='VIEW_3D')
    def execute(self,c):
        if get(c) is None:
            self.report({'ERROR'},'Enable NO3D Hud Overlays in Blender Extensions first')
            return {'CANCELLED'}
        s=config.session(c);c.window_manager.nu3ds.preferences_target=s.key
        bpy.ops.preferences.addon_show(module=__package__)
        return {'FINISHED'}

CLASSES=(NU3DS_Preferences,NU3DS_OT_open_preferences)
