"""Separate, context-aware launchers for existing Modeling operations."""

from dataclasses import dataclass, field

import bpy

from . import attributes, compass, ids, shortcut_operators


@dataclass(frozen=True)
class Action:
    operator: str
    text: str
    icon: str = 'NONE'
    properties: dict = field(default_factory=dict)
    enabled: bool = True


def feature_actions(context):
    # Native pie order: west, east, south, north.
    return (
        Action(shortcut_operators.operator_id(ids.ADD_GENERIC_FTOOL_OT), 'New F-Tool', 'ADD'),
        Action(shortcut_operators.operator_id(ids.EMBED_SELECTED_FTOOLS_OT), 'Embed Selected as F-Tools', 'OUTLINER_OB_GROUP_INSTANCE'),
        Action(shortcut_operators.operator_id(ids.ADD_SPLIT_PLANE_OT), 'Split with Plane', 'MOD_BOOLEAN'),
        Action(shortcut_operators.operator_id(ids.ADD_MESH_LINE_FEATURE_OT), 'Mesh Line as F-Tool', 'MESH_DATA'),
    )


def attribute_actions(context):
    """Describe current actions without changing selection, mode, or mesh data."""
    action_id = lambda name: attributes.action_id(context, name)
    editable = attributes.writable(context)
    try:
        active = attributes.current(context)
    except ValueError:
        active = None
    domain = None
    if context.mode == 'EDIT_MESH':
        try:
            domain = attributes.domain(context)
        except ValueError:
            pass
    compatible = active is not None and (context.mode == 'OBJECT' or active.domain == domain)
    assign = Action(
        action_id('mesh.nu3ds_attribute_assign'),
        ('Assign Value…' if active and active.data_type == 'FLOAT' else
         'Assign True / False…' if context.mode == 'OBJECT' else 'Assign True'),
        'CHECKMARK', enabled=editable and compatible,
    )
    palette = Action(action_id('mesh.nu3ds_attribute_palette'), 'Attribute Palette', 'PREFERENCES')
    find = Action(action_id('mesh.nu3ds_attribute_find'), 'Find Attribute', 'VIEWZOOM')
    if context.mode == 'OBJECT':
        # Four directions; creation and element-selection operations stay in Edit Mode.
        return (
            find, assign, palette,
            Action(action_id('mesh.nu3ds_attribute_rename'), 'Rename Attribute…', 'GREASEPENCIL',
                   enabled=editable and active is not None),
        )
    domain_name = {'POINT': 'Point', 'EDGE': 'Edge', 'FACE': 'Face'}.get(domain, 'Selection')
    can_create = editable and domain is not None
    return (
        Action('mesh.nu3ds_attribute_new', 'New ' + domain_name + ' Mask', 'ADD',
               {'data_type': 'BOOLEAN'}, can_create),
        assign,
        palette,
        find,
        Action('mesh.nu3ds_attribute_new', 'New ' + domain_name + ' Float', 'ADD',
               {'data_type': 'FLOAT'}, can_create),
        Action('mesh.nu3ds_attribute_select',
               'Select Matching…' if active and active.data_type == 'FLOAT' else 'Select True',
               'RESTRICT_SELECT_OFF', enabled=compatible),
        # Keep the original west Mask gesture and expose the panel's Boolean
        # action by name in the previously unused southwest slot.
        Action('mesh.nu3ds_attribute_new', 'New ' + domain_name + ' Boolean', 'ADD',
               {'data_type': 'BOOLEAN'}, can_create),
    )


def draw_actions(layout, actions):
    pie = layout.menu_pie()
    pie.operator_context = 'INVOKE_DEFAULT'
    for action in actions:
        slot = pie.row()
        slot.enabled = action.enabled
        operator = slot.operator(action.operator, text=action.text, icon=action.icon)
        for name, value in action.properties.items():
            setattr(operator, name, value)


class NO3D_MODELING_MT_feature_tools(bpy.types.Menu):
    bl_label = 'Feature Tools'

    def draw(self, context):
        draw_actions(self.layout, feature_actions(context))


class NO3D_MODELING_MT_attributes(bpy.types.Menu):
    bl_label = 'Attribute Authoring'

    def draw(self, context):
        draw_actions(self.layout, attribute_actions(context))


class VIEW3D_OT_no3d_feature_tools_pie(bpy.types.Operator):
    bl_idname = ids.FEATURE_TOOLS_PIE_OT
    bl_label = 'Feature Tools Pie'
    bl_description = 'Open the Feature Tools pie for creation and embedding'

    @classmethod
    def poll(cls, context):
        return context.area is not None and context.area.type == 'VIEW_3D' and context.mode == 'OBJECT'

    def execute(self, context):
        return bpy.ops.wm.call_menu_pie('INVOKE_DEFAULT', name='NO3D_MODELING_MT_feature_tools')

    def invoke(self, context, event):
        return self.execute(context)


class VIEW3D_OT_no3d_attribute_pie(bpy.types.Operator):
    bl_idname = ids.ATTRIBUTE_PIE_OT
    bl_label = 'Attribute Authoring Pie'
    bl_description = 'Open attribute actions for the current mesh and selection mode'

    @classmethod
    def poll(cls, context):
        return (context.area is not None and context.area.type == 'VIEW_3D'
                and attributes.has_mesh(context) and context.mode in {'OBJECT', 'EDIT_MESH'})

    def execute(self, context):
        if context.mode == 'EDIT_MESH':
            region = next((r for r in context.area.regions if r.type == 'WINDOW'), None)
            if region:
                with context.temp_override(region=region):
                    compass.preview()
                    return bpy.ops.wm.call_menu_pie('INVOKE_DEFAULT', name='NO3D_MODELING_MT_compass')
        return bpy.ops.wm.call_menu_pie('INVOKE_DEFAULT', name='NO3D_MODELING_MT_attributes')

    def invoke(self, context, event):
        return self.execute(context)


CLASSES = (NO3D_MODELING_MT_feature_tools, NO3D_MODELING_MT_attributes,
           VIEW3D_OT_no3d_feature_tools_pie, VIEW3D_OT_no3d_attribute_pie)
