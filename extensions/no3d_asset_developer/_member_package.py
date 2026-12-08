"""Prepare an existing member delivery in a background Blender, then reopen it."""
import array
import hashlib
import json
from pathlib import Path
import sys

import bpy


def preview_bytes(asset):
    preview = asset.preview
    if not preview or not all(preview.image_size):
        raise ValueError(f'{asset.name} has no thumbnail')
    return tuple(preview.image_size), array.array('i', preview.image_pixels)


def advertised(path):
    with bpy.data.libraries.load(str(path), assets_only=True) as (src, _):
        return [(key, name) for key in dir(src) if not key.startswith('_')
                if isinstance(getattr(src, key), list) for name in getattr(src, key)]


def inputs(group):
    return {(i.identifier, i.socket_type) for i in group.interface.items_tree
            if getattr(i, 'in_out', None) == 'INPUT'}


def prepare(template, source, output, name, dependency_folder=None):
    listed = advertised(template)
    if len(listed) != 1 or listed[0][0] not in {'objects', 'node_groups'}:
        raise ValueError('Choose a product containing one advertised generator object or node group')
    kind, public_name = listed[0]
    bpy.ops.wm.open_mainfile(filepath=str(template), load_ui=False, use_scripts=False)
    public = getattr(bpy.data, kind)[public_name]
    modifier = None
    if kind == 'objects':
        mods = [m for m in public.modifiers if m.type == 'NODES' and m.node_group]
        if len(mods) != 1:
            raise ValueError('The member object must have one unambiguous generator modifier')
        modifier = mods[0]
    old = modifier.node_group if modifier else public
    old_name = old.name
    with bpy.data.libraries.load(str(source), link=False) as (src, dst):
        if name not in src.node_groups:
            raise ValueError('The selected revision is missing from the verified export')
        dst.node_groups = [name]
    current = dst.node_groups[0]
    if current.bl_idname != old.bl_idname or not inputs(old) <= inputs(current):
        raise ValueError('The new generator is incompatible with the existing modifier socket identifiers')
    size, pixels = preview_bytes(current)
    graph_size = (len(current.nodes), len(current.links))
    # Keep the established datablock name and object modifier input properties.
    old.name = '__previous_member_generator'
    current.name = old_name
    if current.name != old_name:
        raise ValueError('Member generator name collision')
    if modifier:
        current.asset_clear()
    else:
        current.asset_data.catalog_id = old.asset_data.catalog_id
    for key in list(current.keys()):
        if key.startswith(('_no3d_version_', 'no3d_capture_', 'no3d_member_')) or key == 'no3d_product_id':
            del current[key]
    old.user_remap(current)
    bpy.data.node_groups.remove(old)
    public = public if modifier else current
    preview = public.preview_ensure()
    preview.is_image_custom = True
    preview.image_size = size
    preview.image_pixels = pixels
    # Deliver the public asset and its dependencies without legacy scene props.
    isolated = output.with_suffix('.isolated')
    bpy.data.libraries.write(str(isolated), {public}, fake_user=True, compress=True, path_remap='ABSOLUTE')
    bpy.ops.wm.read_factory_settings(use_empty=True)
    with bpy.data.libraries.load(str(isolated), link=False) as (_, dst):
        setattr(dst, kind, [public_name])
    clean = getattr(dst, kind)[0]
    if kind == 'objects':
        bpy.context.scene.collection.objects.link(clean)
    clean.use_fake_user = True
    bpy.ops.outliner.orphans_purge(do_recursive=True)
    for image in bpy.data.images:
        if image.source == 'FILE' and image.filepath and not image.packed_file:
            path = Path(bpy.path.abspath(image.filepath, library=image.library))
            if not path.is_file() and dependency_folder:
                candidate = Path(dependency_folder) / path.name
                if candidate.is_file():
                    image.filepath = str(candidate)
            if not Path(bpy.path.abspath(image.filepath, library=image.library)).is_file():
                raise ValueError(f'Missing texture {path.name}. Choose its folder in Update Existing Member Product.')
    bpy.ops.file.pack_all()
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(output), compress=True, check_existing=False)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if advertised(output) != listed:
        raise ValueError('Member asset type, display name or advertised asset count changed')
    bpy.ops.wm.open_mainfile(filepath=str(output), load_ui=False, use_scripts=False)
    root = getattr(bpy.data, kind)[public_name]
    group = next(m.node_group for m in root.modifiers if m.type == 'NODES' and m.node_group) if kind == 'objects' else root
    if group.name != old_name or (len(group.nodes), len(group.links)) != graph_size:
        raise ValueError('Reopened member generator differs from the selected revision')
    if preview_bytes(root) != (size, pixels):
        raise ValueError('Member tile lost the selected asset preview')
    for block in bpy.data.user_map():
        if block.is_missing or (isinstance(block, bpy.types.Library) and not block.packed_file):
            raise ValueError(f'Unresolved dependency: {block.name}')
        if isinstance(block, bpy.types.Image) and block.source == 'FILE' and block.filepath and not block.packed_file:
            raise ValueError(f'Missing image payload: {block.name}')
    if kind == 'objects' and root.type == 'MESH' and root.name in bpy.context.view_layer.objects:
        evaluated = root.evaluated_get(bpy.context.evaluated_depsgraph_get())
        if not evaluated.data.vertices:
            raise ValueError('Member generator evaluated to an empty mesh')
    return dict(asset=public_name, kind=kind, generator=group.name, nodes=len(group.nodes),
                preview_size=size, preview_sha256=hashlib.sha256(pixels.tobytes()).hexdigest())


if __name__ == '__main__':
    template, source, output, name, *extra = sys.argv[sys.argv.index('--') + 1:]
    print('NO3D_MEMBER_PACKAGE=' + json.dumps(prepare(Path(template), Path(source), Path(output), name, *extra)))
