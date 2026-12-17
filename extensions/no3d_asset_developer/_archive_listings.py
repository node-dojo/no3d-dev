"""Isolated Blender worker for clearing selected dependency marks in WIP copies.

The caller owns backups and installation. Never save over the source, execute
its scripts, or change an open authoring session.
"""
from array import array
import hashlib
import json
from pathlib import Path
import sys

import bpy

if __package__:
    from . import node_fingerprint as fingerprint
    from ._sanitize_asset_exports import signature
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import node_fingerprint as fingerprint
    from _sanitize_asset_exports import signature


def inventory(path, assets_only=False):
    with bpy.data.libraries.load(str(path), assets_only=assets_only) as (src, _):
        return sorted((k, n) for k in dir(src) if not k.startswith('_') and k != 'libraries'
                      and isinstance(getattr(src, k), list) for n in getattr(src, k))


def dependency_set(root):
    users = bpy.data.user_map()
    children = {}
    for child, parents in users.items():
        for parent in parents:
            children.setdefault(parent, set()).add(child)
    found, pending = set(), [root]
    while pending:
        block = pending.pop()
        if block not in found:
            found.add(block)
            pending.extend(children.get(block, ()))
    return found


def mesh_digest(mesh):
    h = hashlib.sha256()
    for items, attr, size, code in ((mesh.vertices, 'co', 3, 'f'),
                                    (mesh.edges, 'vertices', 2, 'i'),
                                    (mesh.loops, 'vertex_index', 1, 'i'),
                                    (mesh.polygons, 'loop_start', 1, 'i')):
        values = array(code, [0]) * (len(items) * size)
        items.foreach_get(attr, values)
        h.update(values)
    return h.hexdigest()


def state(blocks, kept):
    trees = {b for b in blocks if isinstance(b, bpy.types.NodeTree)}
    trees.update(b.node_tree for b in blocks if getattr(b, 'node_tree', None))
    return {
        'graphs': sorted((g.name, fingerprint.hash_json(fingerprint.group_state(g))) for g in trees),
        'meshes': sorted((m.name, mesh_digest(m)) for m in blocks if isinstance(m, bpy.types.Mesh)),
        'modifiers': sorted((b.name, [(m.name, m.type, getattr(getattr(m, 'node_group', None), 'name', ''))
                                       for m in b.modifiers]) for b in blocks if isinstance(b, bpy.types.Object)),
        'metadata': [(k, n, signature(getattr(bpy.data, k)[n])) for k, n in kept],
    }


def stage(job):
    source, dest = Path(job['source']), Path(job['stage'])
    primary = tuple(job['primary'])
    remove = set(map(tuple, job['remove']))
    if dest.exists() or source.resolve() == dest.resolve():
        raise ValueError('Expected a fresh staging path')
    original = inventory(source)
    marks = set(inventory(source, True))
    if not remove or primary not in marks or primary in remove or not remove <= marks:
        raise ValueError('The selected listings or package owner changed')
    kept = sorted(marks - remove)
    bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False, use_scripts=False)
    root = getattr(bpy.data, primary[0])[primary[1]]
    blocks = dependency_set(root)
    if root.library or any(b.is_missing for b in blocks):
        raise ValueError('Unresolved or linked primary dependency')
    marked = {(k, n): getattr(bpy.data, k)[n] for k, n in marks}
    if any(b.library or b not in blocks for b in marked.values()):
        raise ValueError('Contains independent or linked asset listings')
    before = state(blocks, kept)
    for key in remove:
        marked[key].asset_clear()
    bpy.data.libraries.write(str(dest), {root}, compress=True, path_remap='NONE')
    if inventory(dest, True) != kept:
        raise ValueError('Unexpected asset listings after rewrite')
    if inventory(dest) != original:
        raise ValueError('Datablock inventory changed')
    bpy.ops.wm.open_mainfile(filepath=str(dest), load_ui=False, use_scripts=False)
    reopened = getattr(bpy.data, primary[0])[primary[1]]
    after = state(dependency_set(reopened), kept)
    diff = [k for k in before if before[k] != after[k]]
    if diff:
        raise ValueError('Round-trip mismatch in ' + ', '.join(diff))
    return dict(removed=len(remove), graphs=len(before['graphs']), meshes=len(before['meshes']),
                signature=fingerprint.hash_json(before))


def main():
    jobs, report = map(Path, sys.argv[sys.argv.index('--') + 1:])
    with report.open('w', encoding='utf8') as out:
        for job in json.loads(jobs.read_text(encoding='utf8')):
            try:
                result = stage(job)
            except Exception as exc:
                result = {'error': str(exc)}
            print(json.dumps(dict(source=job['source'], **result)), file=out, flush=True)


if __name__ == '__main__':
    main()
