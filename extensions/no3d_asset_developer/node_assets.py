"""Frame transparent node captures and manage group assets in the Node Editor."""
import logging
import re

import bpy
import numpy as np

from . import node_screenshot

log = logging.getLogger(__name__)
SUFFIXES = ('[wip]', '[no3d]')
# Match only known trailing status markers, including older WIP spellings.
_TAG = r'\[(?:wip|no3d)(?:\.(?:wip|no3d))?\]|\((?:wip|no3d)\)'
_ENDING = re.compile(rf'(?:\s*(?:{_TAG})|(?:\s+-\s+|\s+|\.)wip)*(\.\d{{3,}})?$', re.IGNORECASE)


def with_suffix(name, suffix):
    """Keep Blender's numeric disambiguator after a single, spaced tag."""
    name = name.rstrip()
    match = _ENDING.search(name)
    stem = name[:match.start()].rstrip()
    return f"{stem} {suffix}{match[1] or ''}".lstrip()


def selected_group(context):
    if not context.area or context.area.type != 'NODE_EDITOR':
        return None
    node = context.active_node
    if node and node.select and node.type == 'GROUP' and node.node_tree:
        return node
    groups = [n for n in context.selected_nodes or () if n.type == 'GROUP' and n.node_tree]
    return groups[0] if len(groups) == 1 else None


def _compose(pixels, margin, resolution):
    """Center the opaque node bounds with a margin on each side of its long axis."""
    body = pixels[:, :, 3] >= 0.5
    if not body.any():
        # A translucent frame or a small reroute may have no opaque pixels.
        body = pixels[:, :, 3] > 0
    rows = np.flatnonzero(body.any(axis=1))
    cols = np.flatnonzero(body.any(axis=0))
    if not len(rows):
        raise RuntimeError("Blender did not draw any nodes")
    h = int(rows[-1] - rows[0] + 1)
    w = int(cols[-1] - cols[0] + 1)
    side = max(w, h) / (1 - 2 * margin)
    center = (cols[0] + w / 2, rows[0] + h / 2)
    return node_screenshot._render_square(pixels, resolution, center=center, side=side)


def _render_framed(context, scratch, *, fresh_group=None):
    """Lay out a temporary graph, render it on transparency and restore the editor."""
    area = context.area
    region = next(r for r in area.regions if r.type == 'WINDOW')
    space = area.spaces.active

    def layout():
        area.tag_redraw()
        bpy.ops.wm.redraw_timer(type='DRAW_WIN', iterations=1)

    with context.temp_override(area=area, region=region):
        space.path.append(scratch)
        try:
            layout()
            if space.edit_tree != scratch:
                raise RuntimeError("Blender could not display the capture canvas")
            if fresh_group is not None:
                # Blender creates panel states on the first layout.
                panels = {p.identifier: p.default_closed for p in fresh_group.node_tree.interface.items_tree
                          if p.item_type == 'PANEL'}
                for state in fresh_group.panel_states:
                    if state.identifier in panels:
                        state.is_collapsed = panels[state.identifier]
                layout()
            bpy.ops.node.view_all()
            layout()
            rect = (region.x, context.window.height - region.y - region.height,
                    region.width, region.height)
            pixels = node_screenshot._render_node_thumbnail(context, area, rect)
        finally:
            if space.edit_tree == scratch:
                space.path.pop()
            area.tag_redraw()
    return _compose(pixels, *node_screenshot.node_render_settings(context))


def default_capture(context, source):
    """Render a disposable, unconnected instance without editing the working graph."""
    group = source.node_tree
    scratch = bpy.data.node_groups.new("Thumbnail Preview", group.bl_idname)
    try:
        node = scratch.nodes.new(source.bl_idname)
        node.node_tree = group
        # Omit the datablock picker and user count only on this preview instance.
        node.show_options = False
        node.width = group.default_group_node_width
        node.select = False
        return _render_framed(context, scratch, fresh_group=node)
    finally:
        bpy.data.node_groups.remove(scratch)


def _isolate_selection(tree, selected):
    """Trim a copy, keeping reroutes only on paths between selected endpoints."""
    keep = set(selected)
    upstream = {link.to_node: link.from_node for link in tree.links
                if link.to_node.type == 'REROUTE'}
    for link in tree.links:
        if link.to_node.name not in selected:
            continue
        node = link.from_node
        path = set()
        while node in upstream and node.name not in keep and node not in path:
            path.add(node)
            node = upstream[node]
        if node.name in keep:
            keep.update(n.name for n in path)

    tree.nodes.active = None
    for node in list(tree.nodes):
        if node.name not in keep:
            # Blender preserves child positions when a frame is removed.
            tree.nodes.remove(node)
        else:
            node.select = False


def capture_selection(context):
    space = context.space_data
    source = space.edit_tree
    selected = {node.name for node in context.selected_nodes}
    # Shader trees embedded in a material, light or world share their owner's
    # lifetime. Copy the owner so its nodes can be edited and freed safely.
    embedded = source.is_embedded_data
    owner = space.id if embedded else source
    copy = owner.copy()
    try:
        tree = copy.node_tree if embedded else copy
        if tree == source or tree is None:
            raise RuntimeError("Blender could not copy this node tree")
        if copy.asset_data:
            copy.asset_clear()
        _isolate_selection(tree, selected)
        return _render_framed(context, tree)
    finally:
        bpy.data.batch_remove(ids=[copy])


class NODE_OT_no3d_capture_selected(bpy.types.Operator):
    bl_idname = 'node.no3d_capture_selected'
    bl_label = "Capture Selected Nodes"
    bl_description = "Save and copy one transparent PNG of the selected nodes and their connecting wires"

    @classmethod
    def poll(cls, context):
        return bool(context.area and context.area.type == 'NODE_EDITOR'
                    and context.space_data.edit_tree and context.selected_nodes)

    def execute(self, context):
        name = context.space_data.edit_tree.name
        try:
            pixels = capture_selection(context)
            message = node_screenshot.save_screenshot(context, name, pixels, display_rgb=True)
        except Exception as exc:
            log.exception("Selected node capture failed")
            self.report({'ERROR'}, f"Capture failed — {exc}")
            return {'CANCELLED'}
        self.report({'INFO'}, message)
        return {'FINISHED'}


class _GroupAction:
    @classmethod
    def poll(cls, context):
        node = selected_group(context)
        if node is None:
            cls.poll_message_set("Select a group node")
            return False
        if not node.node_tree.is_editable:
            cls.poll_message_set("This node group is linked and read-only")
            return False
        return True


class _AutomaticThumbnail(_GroupAction):
    bl_options = {'UNDO'}
    mark = False

    def execute(self, context):
        node = selected_group(context)
        group = node.node_tree
        created = self.mark and not group.asset_data
        if created:
            group.asset_mark()
        try:
            pixels = default_capture(context, node)
            message = node_screenshot.save_thumbnail(context, group, pixels)
        except Exception as exc:
            log.exception("Node thumbnail failed")
            if created:
                self.report({'WARNING'}, f"Marked {group.name} as an asset. Thumbnail failed — {exc}")
                return {'FINISHED'}
            self.report({'ERROR'}, f"Thumbnail failed — {exc}")
            return {'CANCELLED'}
        self.report({'INFO'}, message)
        return {'FINISHED'}


class NODE_OT_no3d_update_thumbnail(_AutomaticThumbnail, bpy.types.Operator):
    bl_idname = 'node.no3d_update_thumbnail'
    bl_label = "Update Thumbnail"
    bl_description = "Capture the default group layout without the datablock selector"


class NODE_OT_no3d_create_asset(_AutomaticThumbnail, bpy.types.Operator):
    bl_idname = 'node.no3d_create_asset'
    bl_label = "Create New Asset"
    bl_description = "Mark the selected group as an asset and generate its transparent preview"
    mark = True


class NODE_OT_no3d_draw_thumbnail(_GroupAction, node_screenshot._RegionCaptureBase):
    bl_idname = 'node.no3d_draw_thumbnail'
    bl_label = "Draw Boundary Thumbnail Capture"
    bl_description = "Drag a square in this editor to replace the selected group's preview"
    bl_options = {'UNDO'}
    SQUARE_LOCK = True
    SHOW_GUIDES = True
    HINT = "Drag a square for the group preview — Space moves it, Esc cancels"

    def _capture_target(self, context):
        return selected_group(context).node_tree


class NODE_OT_no3d_asset_suffix(_GroupAction, bpy.types.Operator):
    bl_idname = 'node.no3d_asset_suffix'
    bl_label = "Add Suffix"
    bl_description = "Set one suffix on the shared group name, preserving Blender's numeric ending"
    bl_options = {'UNDO'}
    suffix: bpy.props.EnumProperty(items=[(s, s, '') for s in SUFFIXES])

    def execute(self, context):
        group = selected_group(context).node_tree
        group.name = with_suffix(group.name, self.suffix)
        self.report({'INFO'}, group.name)
        return {'FINISHED'}


class NODE_MT_no3d_asset_suffix(bpy.types.Menu):
    bl_idname = 'NODE_MT_no3d_asset_suffix'
    bl_label = "Add Suffix"

    def draw(self, context):
        for suffix in SUFFIXES:
            self.layout.operator('node.no3d_asset_suffix', text=suffix).suffix = suffix


def _actions(layout):
    layout.operator_context = 'INVOKE_DEFAULT'
    layout.operator('node.no3d_update_thumbnail', icon='IMAGE_DATA')
    layout.operator('node.no3d_draw_thumbnail', icon='SELECT_SET')
    layout.menu('NODE_MT_no3d_asset_suffix', icon='SORTALPHA')
    layout.operator('node.no3d_create_asset', icon='ASSET_MANAGER')


class NODE_MT_no3d_create_assets(bpy.types.Menu):
    bl_idname = 'NODE_MT_no3d_create_assets'
    bl_label = "Create Assets"

    def draw(self, context):
        _actions(self.layout)


class NODE_MT_no3d_create_asset_pie(bpy.types.Menu):
    bl_idname = 'NODE_MT_no3d_create_asset_pie'
    bl_label = "Create Asset"

    def draw(self, context):
        _actions(self.layout.menu_pie())


class NODE_OT_no3d_create_asset_pie(_GroupAction, bpy.types.Operator):
    bl_idname = 'node.no3d_create_asset_pie'
    bl_label = "Create Asset Pie"
    bl_description = "Open the selected node group's asset and thumbnail actions"

    def execute(self, context):
        return bpy.ops.wm.call_menu_pie(name='NODE_MT_no3d_create_asset_pie')


def draw_context_menu(self, context):
    if not context.selected_nodes:
        return
    self.layout.operator('node.no3d_capture_selected', icon='IMAGE_DATA')
    if selected_group(context):
        self.layout.menu('NODE_MT_no3d_create_assets', icon='ASSET_MANAGER')
    self.layout.separator()


CLASSES = (NODE_OT_no3d_capture_selected, NODE_OT_no3d_update_thumbnail, NODE_OT_no3d_create_asset,
           NODE_OT_no3d_draw_thumbnail, NODE_OT_no3d_asset_suffix,
           NODE_MT_no3d_asset_suffix, NODE_MT_no3d_create_assets,
           NODE_MT_no3d_create_asset_pie, NODE_OT_no3d_create_asset_pie)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.NODE_MT_context_menu.prepend(draw_context_menu)


def unregister():
    bpy.types.NODE_MT_context_menu.remove(draw_context_menu)
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
