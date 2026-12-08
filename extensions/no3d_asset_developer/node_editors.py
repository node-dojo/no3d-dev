"""Node-editor navigation, with native, user-editable shortcut bindings."""

import bpy
from bpy.props import EnumProperty

_addon_keymaps = []

# Blender pie order: west, east, south, north.
EDITORS = (
    ('SCENE', 'Scene Nodes', 'CompositorNodeTree', 'SCENE'),
    ('SEQUENCER', 'Sequencer Nodes', 'CompositorNodeTree', 'SEQUENCER'),
    ('SHADER', 'Shader Nodes', 'ShaderNodeTree', None),
    ('GEOMETRY', 'Geometry Nodes', 'GeometryNodeTree', 'MODIFIER'),
)


def set_editor(area, editor):
    _, _, tree_type, subtype = next(item for item in EDITORS if item[0] == editor)
    area.ui_type = tree_type
    space = area.spaces.active
    if subtype and hasattr(space, 'node_tree_sub_type'):
        space.node_tree_sub_type = subtype
    area.tag_redraw()


class NODE_OT_no3d_editor_set(bpy.types.Operator):
    bl_idname = 'node.no3d_editor_set'
    bl_label = 'Switch Node Editor'
    bl_description = 'Switch this area to the chosen node editor'

    editor: EnumProperty(items=[(key, label, '') for key, label, _, _ in EDITORS])

    @classmethod
    def poll(cls, context):
        return context.area is not None and context.area.type == 'NODE_EDITOR'

    def execute(self, context):
        if self.editor == 'SEQUENCER' and not hasattr(context.space_data, 'node_tree_sub_type'):
            self.report({'WARNING'}, 'Sequencer Nodes requires Blender with compositor subtypes')
            return {'CANCELLED'}
        set_editor(context.area, self.editor)
        return {'FINISHED'}


class NODE_OT_no3d_geometry_shader_toggle(bpy.types.Operator):
    bl_idname = 'node.no3d_geometry_shader_toggle'
    bl_label = 'Toggle Geometry / Shader Nodes'
    bl_description = 'Cycle only Geometry Nodes and Shader Nodes in this area'

    @classmethod
    def poll(cls, context):
        return context.area is not None and context.area.type == 'NODE_EDITOR'

    def execute(self, context):
        target = 'SHADER' if context.area.ui_type == 'GeometryNodeTree' else 'GEOMETRY'
        set_editor(context.area, target)
        return {'FINISHED'}


class NODE_MT_no3d_editor_pie(bpy.types.Menu):
    bl_label = 'Node Editors'

    def draw(self, context):
        pie = self.layout.menu_pie()
        for key, label, _, _ in EDITORS:
            row = pie.row()
            if key == 'SEQUENCER' and not hasattr(context.space_data, 'node_tree_sub_type'):
                row.enabled = False
            row.operator('node.no3d_editor_set', text=label).editor = key


class NODE_OT_no3d_editor_pie(bpy.types.Operator):
    bl_idname = 'node.no3d_editor_pie'
    bl_label = 'Node Editors Pie'
    bl_description = 'Choose Geometry, Shader, Scene, or Sequencer Nodes'

    @classmethod
    def poll(cls, context):
        return context.area is not None and context.area.type == 'NODE_EDITOR'

    def invoke(self, context, event):
        return bpy.ops.wm.call_menu_pie('INVOKE_DEFAULT', name='NODE_MT_no3d_editor_pie')

    def execute(self, context):
        return bpy.ops.wm.call_menu_pie('INVOKE_DEFAULT', name='NODE_MT_no3d_editor_pie')


_CLASSES = (NODE_OT_no3d_editor_set, NODE_OT_no3d_geometry_shader_toggle,
            NODE_MT_no3d_editor_pie, NODE_OT_no3d_editor_pie)


def register():
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    kc = bpy.context.window_manager.keyconfigs.addon
    if kc is not None:
        # Node Generic also handles empty node editors; scope avoids changing
        # Shift-F3's native switch-to-node-editor behavior in other editors.
        km = kc.keymaps.new(name='Node Generic', space_type='NODE_EDITOR')
        for operator, key in (('node.no3d_editor_pie', 'Q'),
                              ('node.no3d_geometry_shader_toggle', 'F3')):
            kmi = km.keymap_items.new(operator, key, 'PRESS', shift=True)
            _addon_keymaps.append((km, kmi))


def unregister():
    for km, kmi in _addon_keymaps:
        try:
            km.keymap_items.remove(kmi)
        except (ReferenceError, RuntimeError):
            pass
    _addon_keymaps.clear()
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
