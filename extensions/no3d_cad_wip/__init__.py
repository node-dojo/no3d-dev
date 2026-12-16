"""No3d Modeling — live Feature Tool development container."""

from __future__ import annotations
from . import shortcut_operators

import importlib
import sys

import bpy
from bpy.types import AddonPreferences, Operator, Panel

from . import attributes, batch_embed, compass, contexts, feature_tools, feature_workbench, generic_ftool, ids, keymaps, mesh_line, object_references, pies, promote_inputs, split_with_plane


bl_info = {
    "name": "No3d Modeling",
    "author": "Joe Bowers",
    "version": (1, 0, 16),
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
            "attributes", "compass", "feature_workbench", "generic_ftool", "mesh_line", "batch_embed", "keymaps", "object_references", "pies", "promote_inputs",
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

SECTIONS = (feature_workbench, attributes, compass, split_with_plane, generic_ftool, mesh_line, batch_embed, object_references, promote_inputs, feature_tools, pies)
FEATURE_TOOL_SPECS = (
    generic_ftool.FEATURE_TOOL_SPEC,
    split_with_plane.FEATURE_TOOL_SPEC,
)

_addon_keymaps = []


def register():
    if not hasattr(bpy.types.Mesh,"nu3ds_attribute_group"):
        bpy.types.Mesh.nu3ds_attribute_group=bpy.props.PointerProperty(type=bpy.types.GeometryNodeTree)
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    for section in SECTIONS:
        for cls in section.CLASSES:
            bpy.utils.register_class(cls)
    attributes.register_properties()
    feature_workbench.register_properties()
    for spec in FEATURE_TOOL_SPECS:
        feature_tools.register_feature_tool(spec)
    bpy.types.UI_MT_button_context_menu.append(object_references.draw_button_context)
    keyconfig = bpy.context.window_manager.keyconfigs.addon
    if keyconfig is not None:
        for shortcut in keymaps.SHORTCUTS:
            keymap = keyconfig.keymaps.new(name=shortcut.keymap, space_type=shortcut.space_type)
            item = keymap.keymap_items.new(
                shortcut.operator,
                shortcut.key,
                "PRESS",
                shift=shortcut.shift,
                oskey=shortcut.oskey,
                ctrl=shortcut.ctrl,
                alt=shortcut.alt,
            )
            _addon_keymaps.append((keymap, item))
    shortcut_operators.register(__package__, ('no3d_cad',), namespace='object', overrides={})


def unregister():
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
