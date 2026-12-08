"""Background Blender worker. Operates exclusively on a staged file."""
import json
import os
from pathlib import Path
import sys

import bpy


def verify(path, original_name, display_name, origin=None):
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    target = bpy.data.node_groups.get(original_name)
    if not target or not target.asset_data:
        raise ValueError(f'Missing primary node asset {original_name}')
    # Blender exempts bundled asset libraries from Pack Libraries. Localize
    # their actual users in this isolated export, including indirectly linked IDs.
    system_assets = Path(bpy.utils.system_resource('DATAFILES', path='assets')).resolve()
    essentials = {lib for lib in bpy.data.libraries
                  if Path(bpy.path.abspath(lib.filepath, library=lib.parent)).resolve().is_relative_to(system_assets)}
    for block in list(bpy.data.user_map()):
        if block.library in essentials:
            if block.is_missing:
                raise ValueError(f'Missing bundled dependency: {block.name}')
            local = block.make_local()
            if local.library:
                raise ValueError(f'Cannot localize bundled dependency: {block.name}')
            if local != block:
                block.user_remap(local)
    for collection in (bpy.data.objects, bpy.data.materials, bpy.data.collections,
                       bpy.data.node_groups, bpy.data.worlds, bpy.data.brushes,
                       bpy.data.actions, bpy.data.images, bpy.data.meshes, bpy.data.curves):
        for block in collection:
            if block != target and block.asset_data and not block.library:
                block.asset_clear()
    # Re-emitted data must be reopenable when an archive or recovery file moves.
    if bpy.data.libraries:
        bpy.ops.file.pack_libraries()
        missing = [lib.name for lib in bpy.data.libraries if lib not in essentials and not lib.packed_file]
        if missing:
            raise ValueError('Unpacked library dependencies: ' + ', '.join(missing))
    if any(i.source == 'FILE' and i.filepath and not i.packed_file for i in bpy.data.images):
        bpy.ops.file.pack_all()
    if display_name != original_name:
        target.name = display_name
        if target.name != display_name:
            raise ValueError(f'Export name collision: {display_name}')
    if origin:
        for key in list(target.keys()):
            if key.startswith('_no3d_version_'):
                del target[key]
        for key, value in origin.items():
            target['_no3d_version_' + key] = value
    required = set()
    def visit(tree):
        for n in tree.nodes:
            nested = getattr(n, 'node_tree', None)
            if nested is not None and nested.name not in required:
                required.add(nested.name)
                visit(nested)
    visit(target)
    clean = path.with_suffix('.verified')
    blocks = {target}
    legacy_name = origin.get('legacy_name') if origin else None
    if legacy_name and legacy_name != target.name:
        alias = bpy.data.node_groups.get(legacy_name)
        if alias:
            if alias.asset_data or alias.get('_no3d_version_id') != origin['id']:
                raise ValueError('Legacy link name already exists in the export')
        else:
            alias = target.copy()
            alias.asset_clear()
            alias.name = legacy_name
        blocks.add(alias)
    bpy.data.libraries.write(str(clean), blocks, fake_user=True, compress=True, path_remap='ABSOLUTE')
    with bpy.data.libraries.load(str(clean), assets_only=True) as (src, _):
        advertised = sorted((k, n) for k in dir(src) if not k.startswith('_')
                            for n in (getattr(src, k) if isinstance(getattr(src, k), list) else ()))
        if advertised != [('node_groups', display_name)]:
            raise ValueError(f'Expected one listed asset, got {advertised}')
    bpy.ops.wm.open_mainfile(filepath=str(clean), load_ui=False, use_scripts=False)
    reopened = bpy.data.node_groups.get(display_name)
    if not reopened or not reopened.asset_data or not required <= set(bpy.data.node_groups.keys()):
        raise ValueError('Reopened export is missing its root or a nested group')
    for block in bpy.data.user_map():
        if block.is_missing or (isinstance(block, bpy.types.Library) and not block.packed_file):
            raise ValueError(f'Unresolved dependency in reopened export: {block.name}')
        if isinstance(block, bpy.types.Image) and block.source == 'FILE' and block.filepath and not block.packed_file:
            raise ValueError(f'Unpacked image in reopened export: {block.name}')
    os.replace(clean, path)


if __name__ == '__main__':
    path, source, title, *extra = sys.argv[sys.argv.index('--') + 1:]
    verify(Path(path), source, title, json.loads(extra[0]) if extra else None)
