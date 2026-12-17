"""Persistent fingerprints for editable node definitions and their nested groups."""
import hashlib
import json

import bpy


def hash_json(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False,
                                     separators=(',', ':')).encode()).hexdigest()


def plain(value):
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    if isinstance(value, bpy.types.ID):
        lib = value.library
        return [value.bl_rna.identifier, value.name, lib.filepath if lib else '']
    if isinstance(value, set):
        return sorted(value)
    if hasattr(value, 'items'):
        return {k: plain(v) for k, v in value.items()}
    return [plain(v) for v in value]


_SKIP = {'rna_type', 'id_data', 'select', 'dimensions', 'location_absolute', 'internal_links',
         'inputs', 'outputs', 'interface', 'node_tree', 'parent', 'is_active_output',
         'is_registered_node_type', 'is_linked', 'links', 'draw', 'layout', 'warning_propagation',
         'runtime', 'is_multi_input', 'execution_time', 'original', 'preview'}


def properties(obj, trail=()):
    result = {}
    pointer = obj.as_pointer()
    if pointer in trail:
        return getattr(obj, 'name', None)
    for p in obj.bl_rna.properties:
        k = p.identifier
        if k in _SKIP or k.startswith('bl_'):
            continue
        if p.type == 'COLLECTION' and k in {'nodes', 'interface_items'}:
            continue
        if p.is_readonly and p.type not in {'COLLECTION', 'POINTER'}:
            continue
        v = getattr(obj, k, None)
        if p.type == 'COLLECTION':
            result[k] = [properties(i, (*trail, pointer)) for i in v]
        elif p.type == 'POINTER' and v and not isinstance(v, bpy.types.ID):
            if isinstance(v, (bpy.types.Node, bpy.types.NodeSocket)):
                result[k] = [v.bl_rna.identifier, v.name]
            else:
                result[k] = properties(v, (*trail, pointer))
        else:
            result[k] = plain(v)
    return result


def group_state(g):
    nodes = []
    for n in sorted(g.nodes, key=lambda n: n.name):
        entry = [n.bl_idname, properties(n), getattr(n.parent, 'name', ''),
                 getattr(getattr(n, 'node_tree', None), 'name', ''),
                 n.is_active_output if hasattr(n, 'is_active_output') else None]
        for sockets in (n.inputs, n.outputs):
            entry.append([[s.identifier, s.bl_idname, properties(s)] for s in sockets])
        nodes.append(entry)
    links = sorted((l.from_node.name, l.from_socket.identifier, l.to_node.name,
                    l.to_socket.identifier, l.multi_input_sort_id, l.is_muted) for l in g.links)
    interface = [[i.identifier if hasattr(i, 'identifier') else i.name, i.item_type,
                  getattr(i, 'in_out', ''), getattr(i, 'socket_type', ''), properties(i),
                  getattr(i.parent, 'name', '')] for i in g.interface.items_tree]
    custom = {k: plain(v) for k, v in g.items() if not k.startswith('_no3d_version_') and k != 'no3d_product_id'}
    return [nodes, links, interface, custom]


def snapshot(root):
    components = {}
    seen = set()
    def visit(g, key):
        if g.as_pointer() in seen:
            return
        seen.add(g.as_pointer())
        components[key] = hash_json(group_state(g))
        for n in g.nodes:
            other = getattr(n, 'node_tree', None)
            if isinstance(other, bpy.types.NodeTree):
                visit(other, (other.library.filepath + '::' if other.library else '') + other.name)
    visit(root, '<root>')
    data = root.asset_data
    descriptor = [root.name, root.description if hasattr(root, 'description') else '',
                  properties(data) if data else None]
    legacy = hash_json([components, descriptor])
    if root.preview and all(root.preview.image_size):
        from .utils import thumbnail_preview_signature
        descriptor.append(thumbnail_preview_signature(root))
    return {'legacy_fingerprint': legacy, 'fingerprint': hash_json([components, descriptor]), 'groups': components,
            'source': root.name}


def change_note(old, new):
    before, after = old.get('groups', {}), new['groups']
    if not before:
        return 'Checkpoint of ' + new['source']
    added = sorted(after.keys() - before.keys())
    removed = sorted(before.keys() - after.keys())
    changed = sorted(k for k in before.keys() & after.keys() if before[k] != after[k])
    parts = []
    for label, values in [('Added', added), ('Removed', removed), ('Updated', changed)]:
        if values:
            parts.append(label + ' ' + ', '.join(new['source'] if v == '<root>' else v for v in values))
    return '. '.join(parts) or 'Updated asset metadata'
