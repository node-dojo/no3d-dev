"""Local-first Geometry Nodes definition lookup and WIP publication."""

from __future__ import annotations

import os

import bpy


LIB_BLEND = os.path.join(os.path.dirname(__file__), "assets", "no3d_nodes.blend")
FTOOL_BLEND = os.path.join(os.path.dirname(__file__), "assets", "ftool_visibility.blend")


def get_ftool_group(name):
    """Prefer the file's authored F-Tool definition; append the bundled fallback."""
    return _local_group((name,)) or _append_group(FTOOL_BLEND, (name,))


EMBED_BLEND = os.path.join(os.path.dirname(__file__), "assets", "ftool_embed.blend")
EMBED_GROUP = "F-Tool Embed · Transform"
EMBED_DEFINITION = "transform-v1"


def get_ftool_embed_group():
    """Use the promoted transform embed without touching older definitions.

    Numeric Blender suffixes are file-local, so do not resolve `.001` by name.
    Only reuse definitions carrying the identity of the bundled authored asset.
    """
    for group in bpy.data.node_groups:
        if (group.bl_idname == "GeometryNodeTree"
                and group.get("no3d_embed_definition") == EMBED_DEFINITION):
            return group
    return _append_group(EMBED_BLEND, (EMBED_GROUP,))


def get_ftool_visibility_embed_group():
    """Keep older pass-through embeds intact when adding encoded child sources."""
    def restores_positions(tree, seen=None):
        seen = set() if seen is None else seen
        if tree in seen:
            return False
        seen.add(tree)
        for node in tree.nodes:
            if node.bl_idname == "GeometryNodeInputNamedAttribute":
                if node.inputs["Name"].default_value == "og.pos":
                    return True
            if node.type == "GROUP" and node.node_tree and restores_positions(node.node_tree, seen):
                return True
        return False

    for name in ("F-Tool Embed", "F-Tool Embed · Child Visibility"):
        group = _local_group((name,))
        if group is not None and restores_positions(group):
            return group
    group = _append_group(FTOOL_BLEND, ("F-Tool Embed",))
    if group is not None and group.name != "F-Tool Embed":
        group.name = "F-Tool Embed · Child Visibility"
    return group


def _local_group(names):
    for name in names:
        group = bpy.data.node_groups.get(name)
        if group is not None and group.bl_idname == "GeometryNodeTree":
            return group
    return None


def _append_group(blend_path, names):
    if not blend_path or not os.path.exists(blend_path):
        return None
    with bpy.data.libraries.load(blend_path, link=False) as (source, destination):
        selected = next((name for name in names if name in source.node_groups), None)
        if selected is None:
            return None
        destination.node_groups = [selected]
    return destination.node_groups[0]


def registered_asset_blend(library_name, relative_path):
    libraries = bpy.context.preferences.filepaths.asset_libraries
    library = next((item for item in libraries if item.name == library_name), None)
    if library is None:
        return None
    return os.path.join(bpy.path.abspath(library.path), *relative_path)


def get_or_fetch_group(names, *, asset_library=None, asset_blend=None):
    if isinstance(names, str):
        names = (names,)
    group = _local_group(names)
    if group is not None:
        return group
    group = _append_group(LIB_BLEND, names)
    if group is not None:
        return group
    if asset_library and asset_blend:
        return _append_group(registered_asset_blend(asset_library, asset_blend), names)
    return None


def publish_group(group):
    """Publish one definition to the current single-group WIP library."""
    group.use_fake_user = True
    if not group.asset_data:
        group.asset_mark()
    os.makedirs(os.path.dirname(LIB_BLEND), exist_ok=True)
    bpy.data.libraries.write(LIB_BLEND, {group}, fake_user=True, compress=True)
