"""No3d Modeling — live Feature Tool development container."""

from __future__ import annotations
from . import shortcut_operators

import importlib
import sys

import bpy
from bpy.types import AddonPreferences, Operator, Panel

from . import attributes, batch_embed, compass, node_compass, feature_compass, contexts, feature_tools, feature_workbench, generic_ftool, ids, keymaps, mesh_line, object_references, pies, promote_inputs, split_with_plane


bl_info = {
    "name": "No3d Modeling",
    "author": "Joe Bowers",
    "version": (1, 0, 20),
    "blender": (5, 2, 0),
    "location": "View3D > Sidebar > NO3D Dev",
    "description": "Live development container for native No3d CAD workflows",
    "category": "3D View",
}


class NO3D_CAD_Preferences(AddonPreferences):
    bl_idname = __package__

    def draw(self, context):
        layout = self.layout
        layout.label(text="No3d Modeling — native Feature Tool development.")
        layout.label(text="Saved modeling results must remain native to Blender.")
        layout.label(text="Feature Tools: Generic, Split with Plane", icon="NODETREE")


def _reload_package(package_name: str):
    """Reload this small package after the invoking operator has returned."""
    module = sys.modules.get(package_name)
    if module is None:
        return None

    try:
        module.unregister()
        for child_name in (
            "ids", "library", "contexts", "feature_tools", "split_with_plane",
            "attributes", "compass", "node_compass", "feature_compass", "feature_workbench", "generic_ftool", "mesh_line", "batch_embed", "keymaps", "object_references", "pies", "promote_inputs",
        ):
            child = sys.modules.get(f"{package_name}.{child_name}")
            if child is not None:
                importlib.reload(child)
        module = importlib.reload(module)
        module.register()
        print("NO3D_CAD_WIP_RELOAD_OK")
    except Exception as exc:
        print(f"NO3D_CAD_WIP_RELOAD_ERROR: {exc!r}")
    return None


class NO3D_CAD_OT_reload_wip(Operator):
    bl_idname = ids.RELOAD_OT
    bl_label = "Reload No3d Modeling"
    bl_description = "Reload No3d Modeling directly from its development source"
    bl_options = {"INTERNAL"}

    def execute(self, context):
        package_name = __package__
        bpy.app.timers.register(
            lambda: _reload_package(package_name),
            first_interval=0.1,
        )
        self.report({"INFO"}, "No3d Modeling reload queued")
        return {"FINISHED"}


def _draw_feature_tools(layout):
    feature_tools.draw_feature_tools(layout)


class NO3D_CAD_PT_wip(Panel):
    bl_idname = ids.VIEW3D_PANEL
    bl_label = "No3d Modeling"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = ids.NPANEL_CATEGORY

    def draw(self, context):
        layout = self.layout
        header, body = layout.panel('no3d_feature_tools', default_closed=False)
        header.label(text="Feature Tools", icon="NODETREE")
        header.operator(ids.FEATURE_TOOLS_PIE_OT, text='', icon='MENU_PANEL')
        if body is not None: feature_workbench.draw(body, context)
        header, body = layout.panel('no3d_attribute_authoring', default_closed=False)
        header.label(text="Attribute Authoring", icon='SPREADSHEET')
        header.operator(ids.ATTRIBUTE_PIE_OT, text='', icon='MENU_PANEL')
        if body is not None:
            if attributes.has_mesh(context): attributes.draw_controls(body, context)
            else: body.label(text="Select a mesh to view its attributes")
        layout.separator()
        layout.operator(shortcut_operators.operator_id(NO3D_CAD_OT_reload_wip.bl_idname), icon="FILE_REFRESH")


class NO3D_CAD_PT_node_tools(Panel):
    bl_idname = ids.NODE_PANEL
    bl_label = "No3d Modeling"
    bl_space_type = "NODE_EDITOR"
    bl_region_type = "UI"
    bl_category = ids.NPANEL_CATEGORY

    @classmethod
    def poll(cls, context):
        return getattr(context.space_data, "tree_type", None) == "GeometryNodeTree"

    def draw(self, context):
        promote_inputs.draw_node_action(self.layout)
        feature_workbench.draw(self.layout, context)


CLASSES = (
    NO3D_CAD_Preferences,
    NO3D_CAD_OT_reload_wip,
    NO3D_CAD_PT_wip,
    NO3D_CAD_PT_node_tools,
)

SECTIONS = (feature_workbench, attributes, compass, node_compass, feature_compass, split_with_plane, generic_ftool, mesh_line, batch_embed, object_references, promote_inputs, feature_tools, pies)
FEATURE_TOOL_SPECS = (
    generic_ftool.FEATURE_TOOL_SPEC,
    split_with_plane.FEATURE_TOOL_SPEC,
)

_addon_keymaps = []


def _add_shortcut(keymap, shortcut):
    item = keymap.keymap_items.new(
        shortcut.operator, shortcut.key, "PRESS", shift=shortcut.shift,
        oskey=shortcut.oskey, ctrl=shortcut.ctrl, alt=shortcut.alt)
    _addon_keymaps.append((keymap, item))


def _prioritize_node_pie():
    # Blender prepends each add-on binding to the merged map in reverse order.
    # No3d Add can register later on startup. Move only our own default binding.
    for keymap, item in _addon_keymaps:
        if item.idname != node_compass.NODE_OT_no3d_attribute_pie.bl_idname:
            continue
        items = list(keymap.keymap_items)
        if any(k.idname == 'wm.call_menu' and getattr(k.properties, 'name', '') == 'NODE_MT_no3d_add'
               and k.type == 'A' and k.oskey and k.shift for k in items[items.index(item)+1:]):
            shortcut = next(s for s in keymaps.SHORTCUTS if s.operator == item.idname)
            _addon_keymaps.remove((keymap, item))
            keymap.keymap_items.remove(item)
            _add_shortcut(keymap, shortcut)
        break


def register():
    if not hasattr(bpy.types.Mesh,"nu3ds_attribute_group"):
        bpy.types.Mesh.nu3ds_attribute_group=bpy.props.PointerProperty(type=bpy.types.GeometryNodeTree)
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    for section in SECTIONS:
        for cls in section.CLASSES:
            bpy.utils.register_class(cls)
    bpy.types.NODE_MT_add.append(feature_compass.draw_add)
    attributes.register_properties()
    feature_workbench.register_properties()
    for spec in FEATURE_TOOL_SPECS:
        feature_tools.register_feature_tool(spec)
    bpy.types.UI_MT_button_context_menu.append(object_references.draw_button_context)
    keyconfig = bpy.context.window_manager.keyconfigs.addon
    if keyconfig is not None:
        for shortcut in keymaps.SHORTCUTS:
            keymap = keyconfig.keymaps.new(name=shortcut.keymap, space_type=shortcut.space_type)
            _add_shortcut(keymap, shortcut)
        if not bpy.app.background:
            bpy.app.timers.register(_prioritize_node_pie, persistent=True)
    shortcut_operators.register(__package__, ('no3d_cad',), namespace='object', overrides={})


def unregister():
    if bpy.app.timers.is_registered(_prioritize_node_pie):
        bpy.app.timers.unregister(_prioritize_node_pie)
    bpy.types.NODE_MT_add.remove(feature_compass.draw_add)
    feature_workbench.unregister_properties()
    attributes.unregister_properties()
    shortcut_operators.unregister()
    for keymap, item in reversed(_addon_keymaps):
        try:
            keymap.keymap_items.remove(item)
        except (ReferenceError, RuntimeError):
            pass
    _addon_keymaps.clear()
    try:
        bpy.types.UI_MT_button_context_menu.remove(object_references.draw_button_context)
    except ValueError:
        pass
    for spec in reversed(FEATURE_TOOL_SPECS):
        feature_tools.unregister_feature_tool(spec.id)
    for section in reversed(SECTIONS):
        for cls in reversed(section.CLASSES):
            if cls.is_registered:
                bpy.utils.unregister_class(cls)
    for cls in reversed(CLASSES):
        if cls.is_registered:
            bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
